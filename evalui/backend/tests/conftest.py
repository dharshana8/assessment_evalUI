import os
import tempfile

import pytest

# Set before importing the app. CLI helpers and API dependency overrides must
# share one database, including during module-level initialization.
_test_dir = tempfile.TemporaryDirectory(prefix="evalui-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_test_dir.name}/test.db"

from app.database.database import Base, engine
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def isolated_test_db():
    Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()
    _test_dir.cleanup()
