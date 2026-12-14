import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


os.environ.setdefault("ASSET_BACKEND", "memory")


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    from RAG_app.core.embeddings import reset_rate_limiter

    reset_rate_limiter()
    yield
    reset_rate_limiter()
