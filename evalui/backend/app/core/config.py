import os
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "EvalUI"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    # Database Settings
    DB_TYPE: str = os.getenv("DB_TYPE", "mongodb")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./evalui.db")
    MONGODB_URL: str = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
    MONGODB_DB_NAME: str = os.getenv("MONGODB_DB_NAME", "evalui_db")
    
    # NLP Models
    SEMANTIC_MODEL_NAME: str = "sentence-transformers/all-MiniLM-L6-v2"
    NLI_MODEL_NAME: str = "cross-encoder/nli-distilroberta-base"
    SPACY_MODEL_NAME: str = "en_core_web_sm"
    
    # Scoring Weights
    WEIGHT_SEMANTIC: float = 0.45
    WEIGHT_ENTAILMENT: float = 0.45
    WEIGHT_LEXICAL: float = 0.10
    
    # Thresholds
    CONTRADICTION_THRESHOLD: float = 0.60
    KEYWORD_STUFFING_SEMANTIC_MAX: float = 0.45
    KEYWORD_STUFFING_LEXICAL_MIN: float = 0.70

    # Multi-Modal & Resource Limits (8 GB RAM Optimization)
    MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "100"))
    MAX_PDF_PAGES: int = int(os.getenv("MAX_PDF_PAGES", "500"))
    MAX_AUDIO_DURATION_SECONDS: int = int(os.getenv("MAX_AUDIO_DURATION_SECONDS", "600"))
    MAX_VIDEO_SIZE_MB: int = int(os.getenv("MAX_VIDEO_SIZE_MB", "100"))
    MAX_VIDEO_DURATION_SECONDS: int = int(os.getenv("MAX_VIDEO_DURATION_SECONDS", "600"))
    MAX_CONCURRENT_JOBS: int = int(os.getenv("MAX_CONCURRENT_JOBS", "2"))
    
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()