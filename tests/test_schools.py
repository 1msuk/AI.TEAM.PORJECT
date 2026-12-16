"""학교 이름 알아듣기와 학교 전환 테스트 (2026-12-16 실제 사례: '난 대가대야' 뒤에도 계명대 자료가 섞여 나옴)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from app.llm import parse_model_answer
from app.retriever import BM25Index
from app.schools import detect_school
from app.service import QAService
from app.store import open_store

from conftest import ROOT, USER_A

SCHOOLS_DIR = ROOT / "data" / "schools"
ALL = {"대구가톨릭대", "경북대", "영남대", "계명대", "대구대", "금오공대"}


@pytest.mark.parametrize("text, expected", [
    ("난 대가대야", "대구가톨릭대"),
    ("난대가대야", "대구가톨릭대"),
    ("대구가톨릭대학교 수강신청", "대구가톨릭대"),
    ("계대 장학금 알려줘", "계명대"),
    ("경대 휴학", "경북대"),
    ("나 영대 다니는데", "영남대"),
    ("대구대 복학 서류", "대구대"),
    ("금오공대 성적 열람", "금오공대"),
    ("dcu 학사일정", "대구가톨릭대"),
])
def test_detect_school(text, expected):
    assert detect_school(text, ALL) == expected


@pytest.mark.parametrize("text", [
    "단계대로 알려줘",          # '계대'가 단어 중간에 있음
    "수강신청 방법 알려줘",       # 학교 이름 없음
    "경대랑 계대 장학금 비교해줘",  # 두 학교: 어느 쪽인지 정하지 않음
])
def test_detect_school_none(text):
    assert detect_school(text, ALL) is None


def test_detect_school_ignores_schools_without_material():
    assert detect_school("계대 장학금", {"대구가톨릭대"}) is None


class Spy:
    """AI 생성기를 흉내 내며, 받은 자료가 어느 학교 것인지 기록한다."""

    name = "spy"

    def __init__(self, reply="NOT_FOUND"):
        self.reply, self.schools = reply, None

    def generate(self, question, hits):
        self.schools = {h.chunk.filename.split("_")[0] for h in hits}
        return parse_model_answer(self.reply, len(hits))


@pytest.fixture
def school_service(settings):
    def make(generator):
        s = replace(settings, school_data_dir=SCHOOLS_DIR)
        svc = QAService(s, open_store(s), BM25Index(), generator)
        svc.ingest_school_dir(SCHOOLS_DIR)
        return svc
    return make


def test_question_mentioning_school_searches_only_that_school(school_service):
    spy = Spy()
    svc = school_service(spy)
    res = svc.ask(USER_A, "대가대 수강신청 방법 알려줘", "all", None)  # 화면은 '전체 학교'
    assert spy.schools == {"대구가톨릭대"} and res["school"] == "대구가톨릭대"


def test_question_school_overrides_selected_school(school_service):
    spy = Spy()
    svc = school_service(spy)
    res = svc.ask(USER_A, "계대 장학금 알려줘", "all", "대구가톨릭대")
    assert spy.schools == {"계명대"} and res["school"] == "계명대"


def test_general_greeting_with_school_reports_school(school_service):
    svc = school_service(Spy("[일반] 대구가톨릭대학교 학생이시군요!"))
    res = svc.ask(USER_A, "난 대가대야", "all", None)
    assert res["mode"] == "general" and res["school"] == "대구가톨릭대"


def test_selected_school_is_kept_without_mention(school_service):
    spy = Spy()
    svc = school_service(spy)
    res = svc.ask(USER_A, "수강신청 방법 알려줘", "all", "대구가톨릭대")
    assert spy.schools == {"대구가톨릭대"} and res["school"] == "대구가톨릭대"


@pytest.mark.parametrize("text", [
    "저는 학사 도우미예요. 편하게 물어보세요. [일반]",
    "[일반] 저는 학사 도우미예요. 편하게 물어보세요. [일반]",
    "저는 학사 도우미예요. [일반] 편하게 물어보세요.",
])
def test_general_tag_anywhere_is_removed(text):
    out = parse_model_answer(text, 0)
    assert out.mode == "general" and "[일반]" not in out.text and out.text.startswith("저는")
