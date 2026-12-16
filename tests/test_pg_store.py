"""PostgreSQL(Supabase) 저장소 테스트.

TEST_DATABASE_URL이 있을 때만 돈다 (없으면 건너뜀). CI는 PostgreSQL 컨테이너로 자동 실행한다.
API 전체 흐름은 test_api.py가 sqlite·supabase 두 저장소로 각각 확인한다.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.config import Settings
from app.pdf_loader import Chunk
from app.store import SCHOOL_OWNER, Store, open_store

from conftest import TEST_DATABASE_URL, USER_A, USER_B, reset_postgres

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL 없음")


@pytest.fixture
def pg():
    reset_postgres(TEST_DATABASE_URL)
    from app.pg_store import PgStore

    store = PgStore(TEST_DATABASE_URL)
    yield store
    store.close()


def _fill(store) -> int:
    """두 저장소에 똑같은 데이터를 넣는다."""
    doc = store.add_document(SCHOOL_OWNER, "school", "학칙.pdf", 2, "h1", [Chunk(1, 0, "휴학 신청"), Chunk(2, 1, "복학")])
    store.add_document(USER_A, "user", "내자료.pdf", 1, "h2", [Chunk(1, 0, "내 메모")])
    assert doc.scope == "school"
    log1 = store.add_log(owner_id=USER_A, scope="all", user_input="휴학?", ai_output="가능", found=True,
                         sources=[{"file": "학칙.pdf", "page": 1}], latency_ms=100, prompt_version="v1",
                         generator="extractive", verified=None, error=None)
    store.add_log(owner_id=USER_A, scope="all", user_input="통금?", ai_output="", found=False, sources=[],
                  latency_ms=300, prompt_version="v2", generator="gemini", verified=True, error="timeout")
    store.upsert_feedback(log1, USER_A, -1, "별로")
    store.upsert_feedback(log1, USER_A, 1, None)  # 다시 누르면 바뀐다
    return log1


def test_data_survives_restart(pg):
    """배포 서버가 재시작돼도 자료·로그가 남는다 (SQLite 파일을 쓰지 않는 이유)."""
    log_id = _fill(pg)
    pg.close()
    from app.pg_store import PgStore

    again = PgStore(TEST_DATABASE_URL)
    try:
        assert len(again.list_documents(USER_A)) == 2
        assert again.log_owner(log_id) == USER_A
        assert len(again.all_chunks()) == 3
    finally:
        again.close()


def test_same_results_as_sqlite(pg, tmp_path):
    sqlite = Store(tmp_path / "t.db")
    log_pg, log_sq = _fill(pg), _fill(sqlite)
    assert log_pg == log_sq == 1

    def docs(store, user):
        return [(d.owner_id, d.scope, d.filename, d.pages) for d in store.list_documents(user)]

    assert docs(pg, USER_A) == docs(sqlite, USER_A)
    assert docs(pg, USER_B) == docs(sqlite, USER_B) == [(SCHOOL_OWNER, "school", "학칙.pdf", 2)]
    assert [(c.filename, c.page, c.text) for c in pg.all_chunks()] == \
           [(c.filename, c.page, c.text) for c in sqlite.all_chunks()]
    assert pg.count_user_documents(USER_A) == sqlite.count_user_documents(USER_A) == 1

    a, b = pg.stats(), sqlite.stats()
    for key in ("updated_at",):
        a.pop(key), b.pop(key)
    assert a == b
    assert a["questions"] == 2 and a["feedback_count"] == 1 and a["helpful_rate"] == 1.0
    assert a["p95_latency_ms"] == 300 and a["error_rate"] == 0.5
    # 로그가 많아도 p95가 같은 규칙으로 계산된다
    for ms in range(1, 21):
        for store in (pg, sqlite):
            store.add_log(owner_id=USER_B, scope="all", user_input="q", ai_output="a", found=True, sources=[],
                          latency_ms=ms * 10, prompt_version="v1", generator="extractive", verified=None, error=None)
    assert pg.stats()["p95_latency_ms"] == sqlite.stats()["p95_latency_ms"]
    sqlite.close()


def test_delete_only_own_user_documents(pg):
    _fill(pg)
    school = next(d for d in pg.list_documents(USER_A) if d.scope == "school")
    mine = next(d for d in pg.list_documents(USER_A) if d.scope == "user")
    assert pg.delete_document(school.id, SCHOOL_OWNER) is False  # 학교 자료는 지울 수 없음
    assert pg.delete_document(mine.id, USER_B) is False          # 남의 자료
    assert pg.delete_document("not-a-uuid", USER_A) is False      # 잘못된 ID도 오류 없이 False
    assert pg.get_document("not-a-uuid") is None
    assert pg.delete_document(mine.id, USER_A) is True
    assert len(pg.all_chunks()) == 2  # 조각도 같이 지워짐 (on delete cascade)


def test_publishable_key_role_cannot_read_tables(pg):
    """RLS를 켜고 정책을 두지 않았으므로 anon 역할(publishable 키)은 아무 행도 못 본다."""
    import psycopg

    _fill(pg)
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as conn:
        conn.execute("DO $$ BEGIN CREATE ROLE anon NOLOGIN; EXCEPTION WHEN duplicate_object THEN NULL; END $$")
        conn.execute("GRANT SELECT, INSERT ON documents, chat_logs TO anon")  # Supabase 기본 권한과 비슷하게
        with conn.transaction():
            conn.execute("SET LOCAL ROLE anon")
            assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM chat_logs").fetchone()[0] == 0
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("INSERT INTO chat_logs (owner_id, scope, user_input, found, latency_ms,"
                             " prompt_version, generator) VALUES ('x','all','q',true,1,'v1','g')")


def test_missing_schema_gives_clear_message():
    import psycopg

    from app.pg_store import PgStore, SchemaMissingError

    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS feedback, chat_logs, chunks, documents CASCADE")
    try:
        with pytest.raises(SchemaMissingError, match="supabase_schema.sql"):
            PgStore(TEST_DATABASE_URL)
    finally:
        reset_postgres(TEST_DATABASE_URL)


def test_open_store_selects_backend(tmp_path):
    base = replace(Settings(), db_path=tmp_path / "x.db", database_url=TEST_DATABASE_URL)
    s = open_store(replace(base, db_backend="sqlite"))
    assert isinstance(s, Store)
    s.close()
    reset_postgres(TEST_DATABASE_URL)
    p = open_store(replace(base, db_backend="supabase"))
    assert type(p).__name__ == "PgStore"
    p.close()
    with pytest.raises(ValueError, match="DB_BACKEND"):
        open_store(replace(base, db_backend="mysql"))
    with pytest.raises(ValueError, match="DATABASE_URL"):
        open_store(replace(base, db_backend="supabase", database_url=None))
