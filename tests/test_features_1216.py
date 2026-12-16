"""2026-12-16 팀 요청 기능 테스트.

1) 학교별 학사 문의처: '찾지 못함' 안내에 그 학교 담당 부서 전화번호, 문의처 자료(PDF)와 표가 일치
2) 많이 묻는 질문: 실제 질문 빈도로 순위, 개인정보·장난 질문은 빠짐
3) 영어 질문: 한국어로 검색하고 영어로 답함
"""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from app.llm import ENGLISH_DIRECTIVE, GenerationError, parse_model_answer
from app.retriever import BM25Index
from app.schools import SCHOOL_CONTACTS, contact_line, detect_school
from app.service import QAService, question_tag
from app.store import open_store
from app.text import is_english

from conftest import ROOT, USER_A, USER_B, headers

SCHOOLS_DIR = ROOT / "data" / "schools"
SRC_DIR = SCHOOLS_DIR / "src"
ALL = set(SCHOOL_CONTACTS)
USER_C = "33333333-3333-4333-8333-333333333333"


class FakeLLM:
    """AI 생성기 흉내: 받은 질문·자료를 기록하고 정해 둔 답을 돌려준다."""

    name = "fake"

    def __init__(self, reply="NOT_FOUND", translation="휴학 신청 기간", fail_translate=False):
        self.reply, self.translation, self.fail_translate = reply, translation, fail_translate
        self.asked = self.hits = self.translated = None

    def translate_query(self, question):
        self.translated = question
        if self.fail_translate:
            raise GenerationError("번역 실패")
        return self.translation

    def generate(self, question, hits):
        self.asked, self.hits = question, hits
        return parse_model_answer(self.reply, len(hits))


@pytest.fixture
def school_service(settings):
    def make(generator, **overrides):
        s = replace(settings, school_data_dir=SCHOOLS_DIR, **overrides)
        svc = QAService(s, open_store(s), BM25Index(), generator)
        svc.ingest_school_dir(SCHOOLS_DIR)
        return svc
    return make


# ---------------------------------------------------------------------------
# 1) 학교별 학사 문의처
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("school", sorted(SCHOOL_CONTACTS))
def test_contact_table_matches_source_document(school):
    """화면·안내 문구에 쓰는 번호가 근거 자료(원문)에도 그대로 있어야 한다. 한쪽만 고치는 실수를 막는다."""
    text = (SRC_DIR / f"{school}_학사문의처.txt").read_text(encoding="utf-8")
    assert SCHOOL_CONTACTS[school].phone in text


def test_not_found_message_names_the_school_office(school_service):
    svc = school_service(FakeLLM("NOT_FOUND"))
    res = svc.ask(USER_A, "기숙사 통금 몇 시야?", "school", "계명대")
    assert res["found"] is False
    assert "계명대학교" in res["answer"] and SCHOOL_CONTACTS["계명대"].phone in res["answer"]


def test_not_found_without_school_uses_setting(school_service):
    svc = school_service(FakeLLM("NOT_FOUND"), not_found_contact="학사지원팀에 문의해 주세요.")
    res = svc.ask(USER_A, "기숙사 통금 몇 시야?", "school", None)
    assert res["answer"].endswith("학사지원팀에 문의해 주세요.")


def test_contact_question_is_answered_from_documents(settings):
    """'학사지원팀 전화번호' 질문은 문의처 자료에서 근거와 함께 찾는다 (AI 없는 추출 방식으로 확인)."""
    from app.llm import ExtractiveGenerator

    s = replace(settings, school_data_dir=SCHOOLS_DIR)
    svc = QAService(s, open_store(s), BM25Index(), ExtractiveGenerator())
    svc.ingest_school_dir(SCHOOLS_DIR)
    res = svc.ask(USER_A, "휴학 복학 문의 전화번호 알려줘", "school", "금오공대")
    assert res["found"] is True and "054-478-7066" in res["answer"]
    assert res["sources"][0]["file"] == "금오공대_학사문의처.pdf"


def test_schools_api_returns_contacts(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(replace(settings, school_data_dir=SCHOOLS_DIR))) as c:
        body = c.get("/api/schools").json()
    assert set(body["schools"]) == ALL
    assert body["contacts"]["대구대"]["phone"] == SCHOOL_CONTACTS["대구대"].phone


# ---------------------------------------------------------------------------
# 2) 많이 묻는 질문
# ---------------------------------------------------------------------------
def _log(svc, owner, text, mode="grounded", school="계명대"):
    svc.store.add_log(owner_id=owner, scope="all", user_input=text, ai_output="", found=mode == "grounded",
                      sources=[], latency_ms=10, prompt_version="v2", generator="fake", verified=None,
                      error=None, answer_mode=mode, school=school)


def test_popular_ranks_by_distinct_users(school_service):
    svc = school_service(FakeLLM())
    for user in (USER_A, USER_B, USER_C):
        _log(svc, user, "휴학 신청 기간 언제야?")
    for user in (USER_A, USER_B):
        _log(svc, user, "장학금 기준이 뭐야?")
    for _ in range(5):  # 한 사람이 여러 번 물어도 1명으로 센다
        _log(svc, USER_A, "기말고사 언제야?")
    items = svc.popular_questions("계명대")
    assert [i["question"] for i in items] == ["휴학 신청 기간 언제야?", "장학금 기준이 뭐야?"]
    assert items[0]["users"] == 3 and items[0]["tag"] == "학적"


def test_popular_merges_spacing_and_punctuation(school_service):
    svc = school_service(FakeLLM())
    _log(svc, USER_A, "휴학 신청 기간 언제야?")
    _log(svc, USER_B, "휴학신청 기간 언제야")
    _log(svc, USER_C, "휴학 신청 기간 언제야?")
    items = svc.popular_questions("계명대")
    assert len(items) == 1 and items[0]["users"] == 3 and items[0]["question"] == "휴학 신청 기간 언제야?"


@pytest.mark.parametrize("text, mode", [
    ("내 번호 010-1234-5678 휴학 돼?", "grounded"),   # 전화번호
    ("학번 20231234 장학금 받아?", "grounded"),        # 학번
    ("메일 a@b.com 으로 알려줘", "grounded"),          # 이메일
    ("오늘 너무 힘들다", "general"),                  # 자료 근거 없는 일반 대화
    ("기숙사 통금 몇 시야?", "not_found"),             # 찾지 못한 질문
])
def test_popular_excludes_private_or_ungrounded(school_service, text, mode):
    svc = school_service(FakeLLM())
    for user in (USER_A, USER_B, USER_C):
        _log(svc, user, text, mode=mode)
    assert svc.popular_questions("계명대") == []


def test_popular_filters_by_school(school_service):
    svc = school_service(FakeLLM())
    for user in (USER_A, USER_B):
        _log(svc, user, "휴학 신청 기간 언제야?", school="영남대")
    assert svc.popular_questions("계명대") == []
    assert svc.popular_questions("영남대")[0]["question"] == "휴학 신청 기간 언제야?"
    assert svc.popular_questions(None)[0]["users"] == 2  # 전체 학교


def test_ask_logs_school_for_popular(school_service):
    svc = school_service(FakeLLM("휴학 신청은 1월 13일부터입니다. [1]"))
    for user in (USER_A, USER_B):
        svc.ask(user, "휴학 신청 기간 언제야?", "school", "계명대")
    # 답에 근거에 없는 숫자가 있으면 grounded가 아니므로, 숫자 없는 답으로 다시 확인한다
    svc2 = school_service(FakeLLM("휴학은 포털에서 신청합니다. [1]"))
    for user in (USER_A, USER_B):
        svc2.ask(user, "휴학 신청 방법 알려줘", "school", "계명대")
    items = svc2.popular_questions("계명대")
    assert items and items[0]["question"] == "휴학 신청 방법 알려줘"


def test_popular_api(client):
    body = client.get("/api/popular", params={"school": "계명대"}).json()
    assert body == {"items": []}


@pytest.mark.parametrize("text, tag", [
    ("휴학 신청 기간 언제야?", "학적"), ("성적우수장학금 기준", "장학"), ("기말고사 언제야", "일정"),
    ("최대 몇 학점 신청해?", "수강"), ("학사경고 기준", "성적"), ("학사 문의 전화번호", "문의"), ("도서관 위치", "기타"),
])
def test_question_tag(text, tag):
    assert question_tag(text) == tag


# ---------------------------------------------------------------------------
# 3) 영어 질문
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text, expected", [
    ("When is the leave of absence period?", True),
    ("Keimyung scholarship", True),
    ("휴학 신청 언제야?", False),
    ("휴학 deadline 언제야", False),   # 섞이면 한국어로 본다
    ("2027", False),
    ("ok", False),
])
def test_is_english(text, expected):
    assert is_english(text) is expected


@pytest.mark.parametrize("text, school", [
    ("Keimyung leave of absence", "계명대"),
    ("kyungpook scholarship", "경북대"),
    ("Daegu Catholic University exam", "대구가톨릭대"),
    ("Daegu University return to school", "대구대"),
    ("Kumoh grades", "금오공대"),
])
def test_detect_english_school_names(text, school):
    assert detect_school(text, ALL) == school


def test_english_alias_needs_word_boundary():
    assert detect_school("unknown school", ALL) is None


def test_english_question_searches_in_korean_and_answers_in_english(school_service):
    llm = FakeLLM("Leave of absence applications are filed on the portal. [1]", translation="계명대 휴학 신청 방법")
    svc = school_service(llm)
    res = svc.ask(USER_A, "How do I apply for a leave of absence at Keimyung?", "school", None)
    assert llm.translated.startswith("How do I apply")
    assert res["school"] == "계명대" and res["lang"] == "en" and res["found"] is True
    assert any("휴학" in h.chunk.text for h in llm.hits), "한국어 검색어로 휴학 자료를 찾아야 한다"
    assert "[답변 언어]" in llm.asked and "계명대 휴학 신청 방법" in llm.asked
    assert res["answer"].startswith("Leave of absence")


def test_english_not_found_is_english_with_contact(school_service):
    svc = school_service(FakeLLM("NOT_FOUND", translation="기숙사 통금"))
    res = svc.ask(USER_A, "What time is the dorm curfew?", "school", "영남대")
    assert res["lang"] == "en" and res["answer"].startswith("I couldn't find")
    assert SCHOOL_CONTACTS["영남대"].phone in res["answer"]


def test_english_translation_failure_falls_back_to_original(school_service):
    llm = FakeLLM("NOT_FOUND", fail_translate=True)
    res = school_service(llm).ask(USER_A, "When is the final exam?", "school", "계명대")
    assert res["lang"] == "en" and "error" not in res["answer"].lower()
    assert "(검색용 한국어 번역: When is the final exam?)" in llm.asked


def test_korean_question_has_no_english_directive(school_service):
    llm = FakeLLM("NOT_FOUND")
    res = school_service(llm).ask(USER_A, "휴학 신청 기간 언제야?", "school", "계명대")
    assert res["lang"] == "ko" and llm.translated is None and llm.asked == "휴학 신청 기간 언제야?"


def test_english_numbers_guard_allows_numbers_from_documents(school_service):
    """영어 답에도 근거에 없는 숫자를 막는 안전장치가 그대로 동작한다."""
    svc = school_service(FakeLLM("You can take up to 99 semesters of leave. [1]", translation="휴학 기간"))
    res = svc.ask(USER_A, "How long can I take leave?", "school", "계명대")
    assert res["found"] is False


def test_english_contact_line_without_school():
    assert "academic affairs office" in contact_line(None, english=True)


def test_directive_keeps_format_tokens():
    text = ENGLISH_DIRECTIVE.format(ko="휴학")
    assert "NOT_FOUND" in text and "[일반]" in text and "[1]" in text
    assert re.search(r"검색용 한국어 번역: 휴학", text)
