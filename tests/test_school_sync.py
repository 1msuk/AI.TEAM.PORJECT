"""학교 자료를 폴더와 맞추는 동기화 테스트 (SQLite·PostgreSQL 둘 다).

Supabase처럼 재시작 뒤에도 DB가 남으면, 바뀌기 전 PDF가 지워지지 않고 함께 검색되는 문제가 있었다.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from app.llm import ExtractiveGenerator
from app.retriever import BM25Index
from app.service import QAService
from app.store import open_store

from conftest import SAMPLE_DIR, USER_A


def _service(settings) -> QAService:
    return QAService(settings, open_store(settings), BM25Index(), ExtractiveGenerator())


def _school_files(svc: QAService) -> list[str]:
    return sorted(d.filename for d in svc.store.list_documents(USER_A) if d.scope == "school")


def _copy_samples(tmp_path: Path) -> Path:
    folder = tmp_path / "schools"
    shutil.copytree(SAMPLE_DIR, folder)
    return folder


def test_restart_with_same_folder_changes_nothing(settings, tmp_path):
    folder = _copy_samples(tmp_path)
    first = _service(settings)
    added = first.ingest_school_dir(folder)
    chunks = len(first.store.all_chunks())
    again = _service(settings)  # 서버 재시작 (같은 DB)
    assert again.ingest_school_dir(folder) == [] and len(added) == 4
    assert len(again.store.all_chunks()) == chunks


def test_changed_pdf_replaces_old_version(settings, tmp_path):
    folder = _copy_samples(tmp_path)
    svc = _service(settings)
    svc.ingest_school_dir(folder)
    before = _school_files(svc)
    # 학사일정 PDF의 내용이 바뀜 (같은 이름, 다른 내용)
    target = folder / "2027-1학기_학사일정.pdf"
    target.write_bytes((folder / "교내장학금_안내.pdf").read_bytes() + b"\n% changed")
    svc2 = _service(settings)
    added = svc2.ingest_school_dir(folder)
    assert added == ["2027-1학기_학사일정.pdf"]
    assert _school_files(svc2) == before  # 옛 버전이 남지 않음 (파일 수 그대로)
    old_texts = [c.text for c in svc2.store.all_chunks() if c.filename == "2027-1학기_학사일정.pdf"]
    assert old_texts and not any("개강" in t for t in old_texts)  # 바뀌기 전 학사일정 내용이 검색되지 않음


def test_removed_and_renamed_pdfs(settings, tmp_path):
    folder = _copy_samples(tmp_path)
    svc = _service(settings)
    svc.ingest_school_dir(folder)
    (folder / "휴학_복학_안내.pdf").unlink()
    (folder / "교내장학금_안내.pdf").rename(folder / "교내장학금_안내_2027.pdf")
    svc2 = _service(settings)
    svc2.ingest_school_dir(folder)
    files = _school_files(svc2)
    assert "휴학_복학_안내.pdf" not in files and "교내장학금_안내.pdf" not in files
    assert "교내장학금_안내_2027.pdf" in files and len(files) == 3
    assert {c.filename for c in svc2.store.all_chunks()} == set(files)  # 지운 문서의 조각도 없음


def test_empty_or_missing_folder_deletes_nothing(settings, tmp_path):
    folder = _copy_samples(tmp_path)
    svc = _service(settings)
    svc.ingest_school_dir(folder)
    empty = tmp_path / "empty"
    empty.mkdir()
    for d in (empty, tmp_path / "missing"):
        _service(settings).ingest_school_dir(d)
    assert len(_school_files(_service(settings))) == 4  # 설정 실수로 운영 DB를 비우지 않음


def test_user_uploads_are_never_touched(settings, tmp_path, sample_pdf):
    folder = _copy_samples(tmp_path)
    svc = _service(settings)
    svc.ingest_school_dir(folder)
    svc.upload(USER_A, "my_notes.pdf", sample_pdf)
    (folder / "휴학_복학_안내.pdf").unlink()
    svc2 = _service(settings)
    svc2.ingest_school_dir(folder)
    assert "my_notes.pdf" in [d.filename for d in svc2.store.list_documents(USER_A) if d.scope == "user"]
