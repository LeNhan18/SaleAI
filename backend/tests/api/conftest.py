from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from saleai.config import settings
from saleai.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(replace(settings, db_path=tmp_path / "profile.sqlite3", demo_mode=True))) as client:
        yield client
