import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import security


@pytest.fixture(autouse=True)
def _reset_rate_buckets():
    security._rate_buckets.clear()
    yield
    security._rate_buckets.clear()
