"""Test configuration: run the API with ML disabled and an isolated DB."""

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

os.environ["LOSTITEM_DISABLE_ML"] = "1"
os.environ["LOSTITEM_DB_URL"] = "sqlite:///./test_lost_items.db"
os.environ["LOSTITEM_JWT_SECRET"] = "test-secret"
os.environ["LOSTITEM_ALLOWED_ORIGINS"] = "http://localhost:5173"
os.environ["LOSTITEM_AUTH_RATE_LIMIT"] = "1000"

# Remove any stale test DB so tests start clean (absolute path, run from anywhere)
db_file = BACKEND_DIR / "test_lost_items.db"
if db_file.exists():
    os.remove(db_file)
os.environ["LOSTITEM_DB_URL"] = f"sqlite:///{db_file.as_posix()}"
