from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import Settings  # noqa: E402

SAMPLE_DIR = ROOT / "data" / "sample_school"
USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return replace(
        Settings(),
        db_path=tmp_path / "test.db",
        upload_dir=tmp_path / "uploads",
        school_data_dir=SAMPLE_DIR,
        llm_provider="none",
        verify_answers=False,
    )


@pytest.fixture
def client(settings: Settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(settings)) as c:
        yield c


def headers(user: str = USER_A) -> dict[str, str]:
    return {"X-User-Id": user}


@pytest.fixture
def sample_pdf() -> bytes:
    return (SAMPLE_DIR / "휴학_복학_안내.pdf").read_bytes()
