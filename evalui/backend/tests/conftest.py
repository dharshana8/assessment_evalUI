import os
import tempfile

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.database import Base, get_db
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def isolated_test_db():
    """
    Ensure all pytest runs use an isolated temporary SQLite database
    so repeated test runs never pollute evalui.db.
    """
    fd, db_path = tempfile.mkstemp(suffix="_evalui_test.db")
    os.close(fd)
    test_url = f"sqlite:///{db_path}"
    test_engine = create_engine(test_url, connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.pop(get_db, None)
    test_engine.dispose()
    if os.path.exists(db_path):
        os.remove(db_path)
