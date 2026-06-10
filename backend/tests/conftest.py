import os
import sys
from pathlib import Path

# Test environment must be configured before any app module is imported.
os.environ["DATABASE_URL"] = "sqlite:///./test_curbrules.db"
os.environ["AI_PROVIDER"] = "mock"
os.environ["MEDIA_DIR"] = "test_media"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    for f in (Path("test_curbrules.db"),):
        if f.exists():
            f.unlink()
    with TestClient(app) as c:  # context manager triggers lifespan (init + seed)
        yield c
