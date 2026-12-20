"""MongoDB-backed SQLAlchemy-compatible session adapter for EvalUI."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple, Type

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.errors import DuplicateKeyError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import class_mapper
from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList, False_, Null, True_, UnaryExpression

from app.core.config import settings
from app.models.db_models import (
    AssessmentQuestion,
    Assignment,
    CriterionEvaluation,
    Evaluation,
    ReferenceChunk,
    ReferenceDocument,
    RubricCriterion,
    Submission,
    TeacherOverride,
    User,
    VerificationHistory,
)

MODEL_COLLECTIONS: Dict[Type[Any], str] = {
    User: "users",
    Assignment: "assignments",
    RubricCriterion: "rubric_criteria",
    Submission: "submissions",
    Evaluation: "evaluations",
    CriterionEvaluation: "criterion_evaluations",
    TeacherOverride: "teacher_overrides",
    ReferenceDocument: "reference_documents",
    ReferenceChunk: "reference_chunks",
    AssessmentQuestion: "assessment_questions",
    VerificationHistory: "verification_history",
}

# (child_model, fk_field, parent_attr_name, child_backref_name)
RELATIONSHIP_SPECS: Dict[Type[Any], List[Tuple[Type[Any], str, str, Optional[str]]]] = {
    Assignment: [
        (RubricCriterion, "assignment_id", "rubric_criteria", "assignment"),
        (Submission, "assignment_id", "submissions", "assignment"),
    ],
    Submission: [
        (Evaluation, "submission_id", "evaluations", "submission"),
    ],
    Evaluation: [
        (CriterionEvaluation, "evaluation_id", "criterion_evaluations", "evaluation"),
    ],
    RubricCriterion: [
        (CriterionEvaluation, "criterion_id", "criterion_evaluations", "rubric_criterion"),
    ],
    CriterionEvaluation: [
        (TeacherOverride, "criterion_evaluation_id", "teacher_overrides", "criterion_evaluation"),
    ],
    ReferenceDocument: [
        (ReferenceChunk, "document_id", "chunks", "document"),
    ],
    AssessmentQuestion: [
        (VerificationHistory, "question_id", "history", "question"),
    ],
}

BELONGS_TO_SPECS: Dict[Type[Any], List[Tuple[Type[Any], str, str]]] = {
    RubricCriterion: [(Assignment, "assignment_id", "assignment")],
    Submission: [(Assignment, "assignment_id", "assignment")],
    Evaluation: [(Submission, "submission_id", "submission")],
    CriterionEvaluation: [
        (Evaluation, "evaluation_id", "evaluation"),
        (RubricCriterion, "criterion_id", "rubric_criterion"),
    ],
    TeacherOverride: [(CriterionEvaluation, "criterion_evaluation_id", "criterion_evaluation")],
    ReferenceChunk: [(ReferenceDocument, "document_id", "document")],
    VerificationHistory: [(AssessmentQuestion, "question_id", "question")],
}

_client: Optional[MongoClient] = None


def get_mongo_db():
    global _client
    if _client is None:
        _client = MongoClient(settings.MONGODB_URL, serverSelectionTimeoutMS=5000)
    return _client[settings.MONGODB_DB_NAME]


def _ensure_index(collection, keys, **kwargs) -> None:
    try:
        collection.create_index(keys, **kwargs)
    except Exception:
        pass


def init_mongo_db() -> None:
    db = get_mongo_db()
    _ensure_index(db["users"], [("email", ASCENDING)], unique=True, sparse=True)
    _ensure_index(db["assignments"], [("created_by", ASCENDING)])
    _ensure_index(db["rubric_criteria"], [("assignment_id", ASCENDING)])
    _ensure_index(db["submissions"], [("assignment_id", ASCENDING), ("student_id", ASCENDING)])
    _ensure_index(db["evaluations"], [("submission_id", ASCENDING)])
    _ensure_index(db["criterion_evaluations"], [("evaluation_id", ASCENDING)])
    _ensure_index(db["teacher_overrides"], [("criterion_evaluation_id", ASCENDING)])
    _ensure_index(db["reference_documents"], [("faculty_id", ASCENDING)])
    _ensure_index(db["reference_chunks"], [("document_id", ASCENDING), ("faculty_id", ASCENDING)])
    _ensure_index(db["assessment_questions"], [("assignment_id", ASCENDING)])
    _ensure_index(db["verification_history"], [("question_id", ASCENDING), ("faculty_id", ASCENDING)])


def _column_names(model: Type[Any]) -> List[str]:
    return [col.key for col in class_mapper(model).columns]


def _apply_defaults(obj: Any) -> None:
    mapper = class_mapper(type(obj))
    for col in mapper.columns:
        val = getattr(obj, col.key, None)
        if val is None and col.default is not None:
            arg = col.default.arg
            val = arg(None) if callable(arg) else arg
            setattr(obj, col.key, val)
    if getattr(obj, "id", None) is None:
        obj.id = str(uuid.uuid4())


def _to_doc(obj: Any) -> Dict[str, Any]:
    _apply_defaults(obj)
    doc: Dict[str, Any] = {"_id": obj.id}
    for key in _column_names(type(obj)):
        val = getattr(obj, key, None)
        doc[key] = val
    return doc


def _expr_to_filter(expr: Any) -> Dict[str, Any]:
    if isinstance(expr, BooleanClauseList):
        op_name = getattr(expr.operator, "__name__", "")
        clauses = [_expr_to_filter(c) for c in expr.clauses]
        if op_name == "or_":
            return {"$or": clauses}
        return {"$and": clauses}

    if isinstance(expr, BinaryExpression):
        left = expr.left
        right = expr.right
        field = getattr(left, "key", None) or getattr(left, "name", None)
        if field is None:
            return {}
        op_name = getattr(expr.operator, "__name__", "")

        if isinstance(right, True_):
            val = True
        elif isinstance(right, False_):
            val = False
        elif isinstance(right, Null):
            val = None
        elif hasattr(right, "value"):
            val = right.value
        elif hasattr(right, "effective_value"):
            val = right.effective_value
        else:
            val = right

        if op_name == "eq":
            return {field: val}
        if op_name == "ne":
            return {field: {"$ne": val}}
        if op_name == "in_op":
            return {field: {"$in": list(val) if val is not None else []}}
        if op_name == "notin_op":
            return {field: {"$nin": list(val) if val is not None else []}}
        if op_name == "is_":
            return {field: val}
        if op_name == "is_not":
            return {field: {"$ne": val}}
        if op_name == "gt":
            return {field: {"$gt": val}}
        if op_name == "ge":
            return {field: {"$gte": val}}
        if op_name == "lt":
            return {field: {"$lt": val}}
        if op_name == "le":
            return {field: {"$lte": val}}
    return {}


class MongoQuery:
    def __init__(self, session: "MongoSession", model: Type[Any]):
        self.session = session
        self.model = model
        self._filters: List[Dict[str, Any]] = []
        self._sorts: List[Tuple[str, int]] = []
        self._limit: Optional[int] = None
        self._offset: int = 0

    def options(self, *args: Any) -> "MongoQuery":
        return self

    def filter(self, *expressions: Any) -> "MongoQuery":
        for expr in expressions:
            f = _expr_to_filter(expr)
            if f:
                self._filters.append(f)
        return self

    def order_by(self, *clauses: Any) -> "MongoQuery":
        for clause in clauses:
            if isinstance(clause, UnaryExpression):
                col = clause.element
                field = getattr(col, "key", None) or getattr(col, "name", None)
                mod_name = getattr(clause.modifier, "__name__", "")
                direction = DESCENDING if "desc" in mod_name else ASCENDING
                if field:
                    self._sorts.append((field, direction))
            else:
                field = getattr(clause, "key", None) or getattr(clause, "name", None)
                if field:
                    self._sorts.append((field, ASCENDING))
        return self

    def offset(self, n: int) -> "MongoQuery":
        self._offset = n
        return self

    def limit(self, n: int) -> "MongoQuery":
        self._limit = n
        return self

    def _build_query(self) -> Dict[str, Any]:
        if not self._filters:
            return {}
        if len(self._filters) == 1:
            return self._filters[0]
        return {"$and": self._filters}

    def all(self) -> List[Any]:
        col = self.session.mongo_db[MODEL_COLLECTIONS[self.model]]
        cursor = col.find(self._build_query())
        if self._sorts:
            cursor = cursor.sort(self._sorts)
        if self._offset:
            cursor = cursor.skip(self._offset)
        if self._limit is not None:
            cursor = cursor.limit(self._limit)
        return [self.session._hydrate(self.model, doc) for doc in cursor]

    def first(self) -> Optional[Any]:
        col = self.session.mongo_db[MODEL_COLLECTIONS[self.model]]
        cursor = col.find(self._build_query())
        if self._sorts:
            cursor = cursor.sort(self._sorts)
        if self._offset:
            cursor = cursor.skip(self._offset)
        doc = cursor.limit(1)
        docs = list(doc)
        if not docs:
            return None
        return self.session._hydrate(self.model, docs[0])

    def count(self) -> int:
        col = self.session.mongo_db[MODEL_COLLECTIONS[self.model]]
        return col.count_documents(self._build_query())

    def delete(self, synchronize_session: Any = False) -> int:
        col = self.session.mongo_db[MODEL_COLLECTIONS[self.model]]
        res = col.delete_many(self._build_query())
        return res.deleted_count


class MongoSession:
    def __init__(self) -> None:
        self.mongo_db = get_mongo_db()
        self._identity_map: Dict[Tuple[Type[Any], str], Any] = {}
        self._pending_adds: List[Any] = []
        self._pending_deletes: List[Any] = []

    def query(self, model: Type[Any]) -> MongoQuery:
        return MongoQuery(self, model)

    def add(self, obj: Any) -> None:
        _apply_defaults(obj)
        self._identity_map[(type(obj), obj.id)] = obj
        if obj not in self._pending_adds:
            self._pending_adds.append(obj)

    def add_all(self, objs: List[Any]) -> None:
        for obj in objs:
            self.add(obj)

    def delete(self, obj: Any) -> None:
        if obj is not None and obj not in self._pending_deletes:
            self._pending_deletes.append(obj)

    def flush(self) -> None:
        self._persist_pending()

    def commit(self) -> None:
        self._persist_pending()

    def rollback(self) -> None:
        self._pending_adds.clear()
        self._pending_deletes.clear()

    def refresh(self, obj: Any) -> None:
        model = type(obj)
        col = self.mongo_db[MODEL_COLLECTIONS[model]]
        doc = col.find_one({"_id": obj.id})
        if doc:
            for key in _column_names(model):
                if key in doc:
                    setattr(obj, key, doc[key])
            self._load_relationships(obj, set())

    def close(self) -> None:
        self._identity_map.clear()
        self._pending_adds.clear()
        self._pending_deletes.clear()

    def _persist_pending(self) -> None:
        # Handle deletes (with cascade)
        for obj in list(self._pending_deletes):
            self._delete_with_cascade(obj)
        self._pending_deletes.clear()

        # Persist all tracked/added objects (and their child relationships)
        seen: set = set()
        to_save: List[Any] = []

        def collect(item: Any) -> None:
            key = (type(item), getattr(item, "id", None))
            _apply_defaults(item)
            key = (type(item), item.id)
            if key in seen:
                return
            seen.add(key)
            to_save.append(item)
            for child_model, fk_field, attr_name, _ in RELATIONSHIP_SPECS.get(type(item), []):
                children = getattr(item, attr_name, None) or []
                for child in children:
                    setattr(child, fk_field, item.id)
                    collect(child)

        for obj in list(self._pending_adds) + list(self._identity_map.values()):
            collect(obj)

        for item in to_save:
            model = type(item)
            col = self.mongo_db[MODEL_COLLECTIONS[model]]
            doc = _to_doc(item)
            try:
                col.replace_one({"_id": doc["_id"]}, doc, upsert=True)
            except DuplicateKeyError as exc:
                raise IntegrityError(str(exc), params=None, orig=exc) from exc

        self._pending_adds.clear()

    def _delete_with_cascade(self, obj: Any) -> None:
        model = type(obj)
        obj_id = getattr(obj, "id", None)
        if not obj_id:
            return
        for child_model, fk_field, _, _ in RELATIONSHIP_SPECS.get(model, []):
            child_col = self.mongo_db[MODEL_COLLECTIONS[child_model]]
            for child_doc in list(child_col.find({fk_field: obj_id})):
                child_obj = self._hydrate_shallow(child_model, child_doc)
                self._delete_with_cascade(child_obj)
        self.mongo_db[MODEL_COLLECTIONS[model]].delete_one({"_id": obj_id})
        self._identity_map.pop((model, obj_id), None)

    def _hydrate_shallow(self, model: Type[Any], doc: Dict[str, Any]) -> Any:
        obj_id = doc.get("id") or doc.get("_id")
        cache_key = (model, obj_id)
        if cache_key in self._identity_map:
            return self._identity_map[cache_key]
        obj = model()
        for key in _column_names(model):
            if key in doc:
                setattr(obj, key, doc[key])
        if getattr(obj, "id", None) is None and "_id" in doc:
            obj.id = doc["_id"]
        self._identity_map[cache_key] = obj
        return obj

    def _hydrate(self, model: Type[Any], doc: Dict[str, Any], visited: Optional[set] = None) -> Any:
        if visited is None:
            visited = set()
        obj = self._hydrate_shallow(model, doc)
        cache_key = (model, obj.id)
        if cache_key not in visited:
            visited.add(cache_key)
            self._load_relationships(obj, visited)
        return obj

    def _load_relationships(self, obj: Any, visited: set) -> None:
        model = type(obj)
        # Has-many
        for child_model, fk_field, attr_name, backref_name in RELATIONSHIP_SPECS.get(model, []):
            col = self.mongo_db[MODEL_COLLECTIONS[child_model]]
            sort_spec = [("order", ASCENDING)] if hasattr(child_model, "order") else None
            cursor = col.find({fk_field: obj.id})
            if sort_spec:
                cursor = cursor.sort(sort_spec)
            children = []
            for c_doc in cursor:
                child = self._hydrate(child_model, c_doc, visited)
                if backref_name:
                    setattr(child, backref_name, obj)
                children.append(child)
            setattr(obj, attr_name, children)

        # Belongs-to
        for parent_model, fk_field, attr_name in BELONGS_TO_SPECS.get(model, []):
            fk_val = getattr(obj, fk_field, None)
            if fk_val and (parent_model, fk_val) not in visited:
                p_doc = self.mongo_db[MODEL_COLLECTIONS[parent_model]].find_one({"_id": fk_val})
                if p_doc:
                    parent = self._hydrate(parent_model, p_doc, visited)
                    setattr(obj, attr_name, parent)
