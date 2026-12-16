"""프롬프트 v2 일반 대화 모드 테스트.

실제 AI는 부르지 않는다. 가짜 생성기가 프롬프트 v2의 출력 형식([일반], NOT_FOUND, [1])을 흉내 낸다.
실제 모델이 질문을 올바르게 나누는지는 tools/evaluate.py를 실제 키로 돌려 확인한다.
"""

from __future__ import annotations

import sqlite3
from dataclasses import replace

import pytest

from app.llm import GENERAL, NOT_FOUND, Generated, parse_model_answer
from app.service import QAService
from app.store import Store, open_store
from app.retriever import BM25Index

from conftest import SAMPLE_DIR, USER_A


class FakeLLM:
    """프롬프트 v2처럼 답하는 가짜 생성기. 받은 근거 수를 기록한다."""

    name = "fake-llm"

    def __init__(self, reply: str) -> None:
        self.reply, self.calls = reply, []

    def generate(self, question, hits) -> Generated:
        self.calls.append(len(hits))
        return parse_model_answer(self.reply, len(hits))


def _service(settings, generator) -> QAService:
    svc = QAService(settings, open_store(settings), BM25Index(), generator)
    svc.ingest_school_dir(SAMPLE_DIR)
    return svc


def test_parse_general_and_not_found():
    out = parse_model_answer("[일반] 저는 학사 도우미예요. [1]", 0)
    assert out.mode == GENERAL and out.found is False and out.text == "저는 학사 도우미예요." and out.cited == []
    assert parse_model_answer("NOT_FOUND", 2).mode == NOT_FOUND
    assert parse_model_answer("[일반]   ", 0).mode == NOT_FOUND  # 빈 일반 답변은 찾지 못함으로
    assert parse_model_answer("정정은 3월 4일부터입니다. [1]", 1).mode == "grounded"


def test_general_question_is_answered_without_sources(settings):
    llm = FakeLLM("[일반] 저는 가상대학교 학사 도우미예요.")
    svc = _service(settings, llm)
    res = svc.ask(USER_A, "너 누구야?")
    assert llm.calls == [0]  # 관련 자료가 없어도 AI를 불렀다
    assert res["mode"] == "general" and res["found"] is False and res["sources"] == []
    assert res["answer"] == "저는 가상대학교 학사 도우미예요."
    stats = svc.store.stats()
    assert stats["general_rate"] == 1.0 and stats["not_found_rate"] == 0.0


def test_school_question_without_material_still_not_found(settings):
    svc = _service(settings, FakeLLM("NOT_FOUND"))
    res = svc.ask(USER_A, "기숙사 통금 몇 시야?")
    assert res["mode"] == "not_found" and "찾지 못했습니다" in res["answer"]
    assert svc.store.stats()["not_found_rate"] == 1.0


def test_grounded_answer_without_any_material_is_discarded(settings):
    """자료가 0개인데 [1]을 붙인 답은 지어낸 것이므로 보여 주지 않는다."""
    llm = FakeLLM("기숙사 통금은 23시입니다. [1]")
    svc = _service(settings, llm)
    res = svc.ask(USER_A, "기숙사 통금 알려줘")
    assert llm.calls == [0]  # 정말로 자료가 0개인 경우
    assert res["mode"] == "not_found" and res["found"] is False and "23" not in res["answer"]


def test_invented_numbers_are_rejected_even_with_material(settings):
    """'학점'이 맞아 관련 낮은 자료가 넘어가도, 자료에 없는 숫자로 답하면 버린다."""
    llm = FakeLLM("졸업 학점은 130학점입니다. [1]")
    svc = _service(settings, llm)
    res = svc.ask(USER_A, "졸업하려면 몇 학점 들어야 해?")
    assert llm.calls and llm.calls[0] >= 1  # 자료는 넘어갔다
    assert res["mode"] == "not_found" and "130" not in res["answer"]


def test_numbers_from_question_and_reformatted_numbers_are_allowed():
    from app.service import unsupported_numbers

    src = ["성적우수장학금은 직전 학기 평점평균 3.0 이상이고 15학점 이상. 신청 2027. 2. 1.(월)부터 2027. 2. 10.(수)까지"]
    ok = "평점 4.3은 3 이상이라 충족합니다. 15학점 이수와 2027년 2월 1일~2월 10일 신청을 확인하세요."
    assert unsupported_numbers(ok, src, "내 성적이 4.3인데 받을 수 있어?") == set()
    assert unsupported_numbers("130학점이 필요합니다.", src, "졸업 학점?") == {"130"}


def test_grounded_answer_keeps_sources(settings):
    svc = _service(settings, FakeLLM("수강 정정 기간은 2027. 3. 4.부터입니다. [1]"))
    res = svc.ask(USER_A, "수강 정정 기간 언제야?")
    assert res["mode"] == "grounded" and res["sources"][0]["file"] == "2027-1학기_수강신청_안내.pdf"


def test_general_chat_can_be_turned_off(settings):
    llm = FakeLLM("[일반] 안녕하세요")
    svc = _service(replace(settings, general_chat=False), llm)
    res = svc.ask(USER_A, "안녕")
    assert llm.calls == [] and res["mode"] == "not_found"


def test_extractive_generator_is_not_called_without_material(client):
    res = client.post("/api/ask", json={"question": "너 누구야?"},
                      headers={"X-User-Id": USER_A}).json()
    assert res["mode"] == "not_found"  # 키 없는 기본 모드는 예전과 같다


def test_old_sqlite_db_gets_new_column(tmp_path):
    """answer_mode 열이 생기기 전에 만든 var/app.db도 그대로 열린다."""
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE chat_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,"
                 " owner_id TEXT NOT NULL, scope TEXT NOT NULL, user_input TEXT NOT NULL, ai_output TEXT,"
                 " found INTEGER NOT NULL, sources_json TEXT NOT NULL DEFAULT '[]', latency_ms INTEGER NOT NULL,"
                 " prompt_version TEXT NOT NULL, generator TEXT NOT NULL, verified INTEGER, error TEXT)")
    conn.commit()
    conn.close()
    store = Store(path)
    store.add_log(owner_id=USER_A, scope="all", user_input="q", ai_output="a", found=False, sources=[],
                  latency_ms=1, prompt_version="v2", generator="gemini", verified=None, error=None,
                  answer_mode="general")
    assert store.stats()["general_rate"] == 1.0
    store.close()


def test_llm_gets_candidates_even_with_typos(settings):
    """오타·개인 상황이 섞여 핵심어 점수가 낮아도 AI 생성기에는 자료 후보를 넘긴다 (2026-12-16 실제 실패 사례)."""
    llm = FakeLLM("평점 기준은 충족하지만 15학점 이수 여부는 확인이 필요합니다. [1]")
    svc = _service(settings, llm)
    res = svc.ask(USER_A, "내 성적이 4.3인데 성적 우수 장학금 받으룻있나?")
    assert llm.calls and llm.calls[0] >= 1
    assert res["mode"] == "grounded" and res["sources"][0]["file"] == "교내장학금_안내.pdf"


def test_extractive_keeps_strict_threshold(client):
    res = client.post("/api/ask", json={"question": "내 성적이 4.3인데 성적 우수 장학금 받으룻있나?"},
                      headers={"X-User-Id": USER_A}).json()
    assert res["mode"] == "not_found"  # 판단 능력 없는 기본 모드는 엉뚱한 문장을 인용하지 않도록 그대로 엄격


def test_llm_gets_whole_page_of_uploaded_pdf(settings):
    """구어체·동의어 질문(자료↔서류)에서도 정답 쪽 전체가 AI에게 간다 (2026-12-16 업로드 PDF 실패 사례)."""
    from app.pdf_loader import Chunk

    llm = FakeLLM("NOT_FOUND")
    seen = {}

    def generate(question, hits):
        seen["pages"] = [(h.chunk.filename, h.chunk.page, h.chunk.text) for h in hits]
        return parse_model_answer("제대 복학은 병적증명서를 첨부합니다. [1]", len(hits))

    llm.generate = generate
    svc = _service(settings, llm)
    # 한 쪽이 두 조각으로 나뉜 업로드 자료: 서류 표가 조각 경계에서 잘린 상황
    svc.store.add_document(USER_A, "user", "복학안내.pdf", 2, "h-upload", [
        Chunk(1, 0, "복학신청 기간과 등록금 납부 안내"),
        Chunk(2, 1, "복학 신청 방법 일반 복학 온라인 신청 증빙 서류 없음 제대 복학 1. 병적증명서 2. 주민등록초본"),
        Chunk(2, 2, "4. 전역 예정증명서 질병 복학 교무학사팀 방문 신청 병원의 진단서"),
    ])
    svc.reindex()
    svc.ask(USER_A, "복학 신청을 할라믄 어떤 자료가 필요함?", "mine")
    page2 = [t for f, p, t in seen["pages"] if f == "복학안내.pdf" and p == 2]
    assert page2 and "병적증명서" in page2[0] and "진단서" in page2[0]  # 두 조각이 한 쪽으로 합쳐짐
    assert len({(f, p) for f, p, _ in seen["pages"]}) == len(seen["pages"])  # 같은 쪽은 한 번만
