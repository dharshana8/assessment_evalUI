export type QuestionType = 'DESCRIPTIVE' | 'MATHEMATICAL' | 'WORKFLOW' | 'STRUCTURED';

export type CriterionStatus =
  | 'ENTAILED'
  | 'PARTIAL'
  | 'CONTRADICTED'
  | 'UNSUPPORTED'
  | 'REFERENCE_REVIEW_REQUIRED'
  | 'MATHEMATICAL_EVALUATED'
  | 'MATHEMATICAL_REVIEW_REQUIRED'
  | 'MATHEMATICAL_UNAPPROVED_REF'
  | 'OCR_REVIEW_REQUIRED'
  | 'NOT_IMPLEMENTED'
  | (string & {});

export interface RubricCriterion {
  id?: string;
  description: string;
  max_marks: number;
  keywords: string[];
  order?: number;
}

export interface Assignment {
  id: string;
  title: string;
  subject: string;
  question: string;
  reference_answer?: string;
  total_marks: number;
  created_at: string;
  rubric_criteria: RubricCriterion[];
}

export interface Evidence {
  sentence_id: number;
  text: string;
  similarity: number;
  entailment: number;
  contradiction: number;
  status: string;
}

export interface CriterionEvaluation {
  id: string;
  criterion_id: string;
  description: string;
  criterion_name?: string | null;
  max_marks: number;
  awarded_marks: number;
  semantic_score: number;
  entailment_score: number;
  contradiction_probability: number;
  lexical_score: number;
  evidence_strength?: number | null;
  status: CriterionStatus;
  evidence?: Evidence | null;
  supporting_evidence?: string | null;
  missing_concepts: string[];
  contradiction_detail?: string | null;
  improvement_suggestion?: string | null;
  scoring_reason?: string | null;
  keyword_stuffing_detected: boolean;
  feedback: string;
  override_score?: number | null;
  override_reason?: string | null;
  evaluator_type?: string | null;
  final_answer_match?: boolean | null;
  unit_check_passed?: boolean | null;
  expected_unit?: string | null;
  review_required?: boolean | null;
  review_reason?: string | null;
}

export interface SentenceStruct {
  sentence_id: number;
  text: string;
  tokens: string[];
}

export interface EvaluationResultData {
  evaluation_id: string;
  submission_id: string;
  assignment_id: string;
  assignment_title: string;
  question: string;
  student_id: string;
  student_answer: string;
  total_score: number;
  final_score: number;
  max_score: number;
  percentage: number;
  processing_time: number;
  sentences: SentenceStruct[];
  criteria: CriterionEvaluation[];
  source_provenance?: { criterion_id: string; verification_status: string; source_documents: string[]; cited_pages: string[] }[];
  diagnostic_summary: string;
  reliability?: {
    score?: number;
    status?: string;
    issues?: string[];
  };
  duplicate?: {
    flag?: boolean;
    type?: string;
    score?: number;
  };
  confidence?: {
    score?: number;
    level?: string;
    confidence_score?: number;
    confidence_level?: string;
    review_required?: boolean;
    reasons?: string[];
  };
  created_at: string;
}
