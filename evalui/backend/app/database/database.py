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
        # Safe additive migration for existing users table
        with engine.connect() as conn:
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

    def get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()
