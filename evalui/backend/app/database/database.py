from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
from app.models.db_models import Base

IS_MONGODB = settings.DB_TYPE.lower() == "mongodb"

if IS_MONGODB:
    from app.database.mongo_db import MongoSession, init_mongo_db

    engine = None

    def SessionLocal():
        return MongoSession()

    def init_db():
        init_mongo_db()

    def get_db():
        db = MongoSession()
        try:
            yield db
        finally:
            db.close()
else:
    # Set connect_args for SQLite if used
    connect_args = {"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {}

    engine = create_engine(
        settings.DATABASE_URL,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True
    )

    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def init_db():
        Base.metadata.create_all(bind=engine)
        # Safe additive migrations — each wrapped in its own try/except so a
        # column that already exists (duplicate column error) is silently skipped.
        with engine.connect() as conn:
            # --- pre-existing migrations (must remain) ---
            try:
                conn.execute(text("ALTER TABLE users ADD COLUMN hashed_password VARCHAR(255)"))
                conn.commit()
            except Exception:
                pass
            try:
                conn.execute(text("ALTER TABLE assignments ADD COLUMN is_published BOOLEAN DEFAULT 1"))
                conn.commit()
            except Exception:
                pass

            # --- Phase 2 migrations ---

            # Persist OCR/audio/video extraction confidence on the submission so
            # the evaluator router can flag low-confidence extractions for human review.
            try:
                conn.execute(text("ALTER TABLE submissions ADD COLUMN ocr_confidence FLOAT"))
                conn.commit()
            except Exception:
                pass

            # Record which evaluator engine produced each criterion result.
            # NULL and 'DESCRIPTIVE' are both treated as the existing PS6 engine.
            try:
                conn.execute(text(
                    "ALTER TABLE criterion_evaluations ADD COLUMN evaluator_type VARCHAR(30) DEFAULT 'DESCRIPTIVE'"
                ))
                conn.commit()
            except Exception:
                pass

            # question_type on AssessmentQuestion drives evaluator routing.
            # DEFAULT 'DESCRIPTIVE' ensures every existing row continues to use PS6.
            try:
                conn.execute(text(
                    "ALTER TABLE assessment_questions ADD COLUMN question_type VARCHAR(30) DEFAULT 'DESCRIPTIVE'"
                ))
                conn.commit()
            except Exception:
                pass

            # --- Phase 3 migrations ---

            # question_id on RubricCriterion links each criterion to its AssessmentQuestion.
            # NULL for legacy criteria; those fall back to assignment-level question_type.
            try:
                conn.execute(text(
                    "ALTER TABLE rubric_criteria ADD COLUMN question_id VARCHAR(36)"
                ))
                conn.commit()
            except Exception:
                pass

    def get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()
