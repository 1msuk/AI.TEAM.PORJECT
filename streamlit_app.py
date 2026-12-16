"""Streamlit 화면 (Streamlit Community Cloud 배포용 메인 파일).

실행:  streamlit run streamlit_app.py

FastAPI 서버(backend/app/main.py)와 같은 QAService를 직접 호출한다.
검색·답변·저장 로직은 backend/app에만 두고, 이 파일은 화면만 맡는다.
비밀 값은 코드에 쓰지 않고 Streamlit Secrets(환경변수)로만 받는다.

디자인: 밝은 배경, 검정에 가까운 글자, 강조색은 보라색 하나. 크고 촘촘한 제목,
번호를 붙인 패널(01·02·03), 얇은 선으로 나눈 목록. 색과 글꼴은 아래 CSS 맨 위 변수만 바꾸면 된다.

보안: 문서·질문·AI 답변처럼 밖에서 들어온 글은 html.escape()를 거친 뒤에만 HTML로 그린다.
"""

from __future__ import annotations

import html
import logging
import sys
import uuid
from pathlib import Path

import streamlit as st

BACKEND_DIR = str(Path(__file__).resolve().parent / "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.config import load_settings  # noqa: E402
from app.llm import build_generator  # noqa: E402
from app.retriever import BM25Index  # noqa: E402
from app.service import NotFoundError, QAService, UserInputError  # noqa: E402
from app.store import Store  # noqa: E402

log = logging.getLogger("app.streamlit")

SCOPE_LABELS = {"all": "전체", "school": "학교 자료", "mine": "내 자료"}
ALL_SCHOOLS = "__all__"
DEFAULT_SCHOOL = "대구가톨릭대"
SCHOOL_NAMES = {  # 파일명 앞부분 -> 화면에 보일 정식 이름
    "대구가톨릭대": "대구가톨릭대학교",
    "계명대": "계명대학교",
    "대구대": "대구대학교",
    "경북대": "경북대학교",
    "영남대": "영남대학교",
    "금오공대": "금오공과대학교",
}
DATA_CHECKED = "2026-12-16"  # data/schools/src 원문을 공식 홈페이지와 대조한 날짜
# 학교마다 실제 자료로 답이 나오는 질문만 넣는다 (자료가 많은 대구가톨릭대는 규정 위주).
FAQ_BY_SCHOOL: dict[str, list[str]] = {
    "대구가톨릭대": [
        "휴학은 최대 몇 학기까지 할 수 있어?",
        "한 학기 최대 몇 학점 신청 가능해?",
        "학사경고 기준이 뭐야?",
        "수강포기는 몇 과목까지 돼?",
        "기말고사 언제야?",
    ],
    "대구대": ["2학기 수강신청 언제야?", "2학기 기말고사 언제야?", "수강포기 신청기간 언제야?", "휴학 신청기간 언제야?"],
    "경북대": ["2학기 수강신청 언제야?", "2학기 기말고사 언제야?", "1학기 중간고사 언제야?"],
    "계명대": ["1학기 수강신청 언제야?", "1학기 수강정정 언제야?", "2학기 등록기간 언제야?"],
    "영남대": ["2학기 수강정정 언제야?", "2학기 수강취소 언제야?"],
    "금오공대": ["2학기 수강신청 언제야?", "2027학년도 1학기 수강신청 언제야?", "등록기간 언제야?"],
}
FAQ_DEFAULT = ["2학기 수강신청 언제야?", "2학기 기말고사 언제야?", "1학기 수강신청 언제야?"]

CSS = """
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Libre+Franklin:wght@400;500;600;700;800;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">
<style>
:root {
  --ink: #0a0a0a; --muted: #6b6b6b; --line: #e6e4df; --paper: #fafaf9; --card: #ffffff;
  --violet: #6d28d9; --violet-weak: #f1ebff; --ok: #15803d; --warn: #b45309;
  --r-lg: 22px; --r-md: 16px; --r-sm: 12px; --soft-line: #e9e6e0;
  --shadow: 0 1px 2px rgba(17,17,17,.04), 0 8px 24px rgba(17,17,17,.06);
  --font: "Libre Franklin", "Pretendard", system-ui, -apple-system, "Noto Sans KR", sans-serif;
}
html, body, [class*="css"], .stApp, .stMarkdown, button, input, textarea { font-family: var(--font) !important; }
.stApp { background: var(--paper); color: var(--ink); }
#MainMenu, footer, [data-testid="stDecoration"] { visibility: hidden; }
.block-container { max-width: 1120px; padding-top: 2.2rem; padding-bottom: 4rem; }

/* 상단 바 */
.topbar { display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid var(--ink); padding-bottom:12px; margin-bottom:40px; font-size:13px; }
.topbar .brand { font-weight:900; letter-spacing:-.02em; font-size:15px; }
.topbar .brand span { color: var(--violet); }
.topbar .meta { color: var(--muted); }

/* 라벨: (01) 같은 번호 + 작은 대문자 느낌 */
.label { font-size:12px; font-weight:600; letter-spacing:.08em; text-transform:uppercase; color: var(--muted); }
.label b { color: var(--violet); font-weight:700; }

/* 히어로 */
.stMarkdown h1.hero-title, h1.hero-title { font-size: clamp(46px, 6.6vw, 96px) !important; line-height: 1.0 !important; font-weight: 900 !important; letter-spacing: -.055em !important; margin: 14px 0 0 !important; padding: 0 !important; }
.hero-title em { font-style: normal; color: var(--violet); }
.hero-desc { font-size: 16px; line-height: 1.7; color: #3a3a3a; margin: 6px 0 22px; }
.stats { display:grid; grid-template-columns: repeat(3, 1fr); border-top:1px solid var(--ink); }
.stat { padding: 14px 0 4px; }
.stat + .stat { border-left:1px solid var(--line); padding-left:16px; }
.stat .num { font-size: 38px; font-weight: 800; letter-spacing: -.04em; line-height: 1; }
.stat .cap { font-size: 12px; color: var(--muted); margin-top: 6px; }

/* 기능 패널 01·02·03 */
.panels { display:grid; grid-template-columns: repeat(3, 1fr); gap:14px; margin: 56px 0 8px; }
.panel { padding: 24px 22px 24px; background: var(--card); min-height: 190px; display:flex; flex-direction:column; border:1px solid var(--soft-line); border-radius: var(--r-lg); box-shadow: var(--shadow); }
.panel .no { font-size: 13px; font-weight:700; color: var(--muted); }
.panel h3 { font-size: 26px; font-weight: 800; letter-spacing: -.04em; margin: 18px 0 8px; line-height:1.1; }
.panel p { font-size: 14px; color: #444; line-height:1.6; margin:0 0 14px; flex:1; }
.panel.dark { background: var(--ink); color: #fff; }
.panel.dark p { color: #cfcfcf; } .panel.dark .no { color:#9a9a9a; }
.pill { display:inline-block; width:max-content; font-size:11px; font-weight:700; letter-spacing:.04em; padding:4px 10px; border-radius:999px; border:1px solid currentColor; }
.pill.live { color: var(--ok); } .pill.soon { color: #c4b5fd; }

/* 진행 단계 */
.steps { display:grid; grid-template-columns: repeat(4, 1fr); margin: 18px 0 56px; }
.step { border-top: 3px solid var(--line); padding-top: 12px; padding-right: 14px; }
.step.on { border-top-color: var(--violet); }
.step .n { font-size: 12px; font-weight:700; color: var(--violet); }
.step b { display:block; font-size: 17px; letter-spacing:-.02em; margin: 6px 0 4px; }
.step span { font-size: 13px; color: var(--muted); line-height: 1.55; }

/* 탭 (Streamlit 1.4x 이후 구조와 이전 구조 모두) */
[data-testid="stTab"] p, .stTabs [data-baseweb="tab"] p { font-size: 18px !important; font-weight: 700 !important; letter-spacing: -.02em; }
[data-testid="stTab"], .stTabs [data-baseweb="tab"] { padding: 10px 2px 12px !important; margin-right: 22px; color: var(--muted); }
[data-testid="stTab"][aria-selected="true"], [data-testid="stTab"][data-selected], .stTabs [aria-selected="true"] { color: var(--ink) !important; }
.react-aria-SelectionIndicator, .stTabs [data-baseweb="tab-highlight"] { background: var(--violet) !important; height: 3px !important; }
.stTabs [data-baseweb="tab-list"], [role="tablist"] { border-bottom: 1px solid var(--ink); }
.stTabs [data-baseweb="tab-panel"], [role="tabpanel"] { padding-top: 26px; }
/* 질문 상자: 둥근 카드 안에 둥근 입력칸 */
[data-testid="stForm"] { background:#fff; border:1px solid var(--soft-line) !important; border-radius: var(--r-lg) !important; padding: 18px 18px 10px !important; box-shadow: var(--shadow); }
[data-testid="stTextInputRootElement"], [data-testid="stTextAreaRootElement"], .stTextInput [data-baseweb="input"], .stTextArea [data-baseweb="textarea"] { border-radius: var(--r-md) !important; border: 1.5px solid var(--soft-line) !important; background: #faf9f7 !important; transition: border-color .15s ease, box-shadow .15s ease, background .15s ease; overflow: hidden; }
[data-testid="stTextInputRootElement"]:focus-within, [data-testid="stTextAreaRootElement"]:focus-within, .stTextInput [data-baseweb="input"]:focus-within, .stTextArea [data-baseweb="textarea"]:focus-within { border-color: #a78bfa !important; background:#fff !important; box-shadow: 0 0 0 4px var(--violet-weak) !important; }
.stTextInput input, .stTextArea textarea { border: 0 !important; background: transparent !important; font-size: 16px !important; padding: 15px 16px !important; }
.stTextInput input::placeholder { color: #a3a09a; }
[data-testid="InputInstructions"] { display:none; }
/* 학교 선택 상자 */
.stSelectbox .react-aria-ComboBox > div, .stSelectbox [data-baseweb="select"] > div { border-radius: var(--r-md) !important; border: 1.5px solid var(--soft-line) !important; background:#fff !important; min-height: 46px; font-weight:600; }
.stSelectbox .react-aria-ComboBox > div:focus-within, .stSelectbox [data-baseweb="select"] > div:focus-within { border-color:#a78bfa !important; box-shadow: 0 0 0 4px var(--violet-weak) !important; }
/* 자료 범위 라디오를 둥근 칩처럼 */
.stRadio [role="radiogroup"] { gap: 6px; flex-wrap: wrap; }
.stRadio [role="radiogroup"] label { background:#f4f2ee; border-radius:999px; padding: 6px 14px 6px 10px; margin:0 !important; }
.stRadio [role="radiogroup"] label:has(input:checked) { background: var(--violet-weak); color: var(--violet); }
.stRadio [role="radiogroup"] label p { font-size: 14px; font-weight: 600; }
.stButton button, .stFormSubmitButton button, .stDownloadButton button {
  border-radius: 999px; font-weight: 700; letter-spacing: -.01em; border: 1.5px solid var(--soft-line); background: #fff; color: var(--ink); padding: .5rem 1.25rem; transition: background .15s ease, color .15s ease, transform .1s ease; }
.stFormSubmitButton button[kind="primaryFormSubmit"], .stButton button[kind="primary"] { background: var(--ink); color:#fff; border-color: var(--ink); min-height: 46px; }
.stFormSubmitButton button:hover, .stButton button:hover { background: var(--violet); color:#fff; border-color: var(--violet); }
.stFormSubmitButton button:active, .stButton button:active { transform: scale(.98); }
/* 자주 묻는 질문 버튼을 목록처럼 */
[class*="st-key-faq_"] .stButton button { justify-content:flex-start !important; width:100%; text-align:left; border-radius: var(--r-md); border:1px solid var(--soft-line); background:#fff; padding: 13px 16px; font-weight:600; box-shadow: 0 1px 2px rgba(17,17,17,.04); }
[class*="st-key-faq_"] .stButton button:hover { background: var(--violet-weak); color: var(--violet); border-color: #ddd0fb; }

/* 답변 */
.q-echo { font-size: 13px; color: var(--muted); margin: 8px 0 6px; }
.q-echo b { color: var(--ink); }
.answer { background: #fff; border: 1px solid var(--soft-line); border-left: 6px solid var(--violet); border-radius: var(--r-lg); box-shadow: var(--shadow); padding: 22px 24px; font-size: 17px; line-height: 1.7; letter-spacing:-.01em; }
.answer.miss { border-left-color: var(--warn); color: #5b3a10; }
.src { display:grid; grid-template-columns: 44px 1fr; gap: 10px; background:#fff; border:1px solid var(--soft-line); border-radius: var(--r-md); padding: 14px 16px; margin-top: 10px; }
.src .i { font-weight:800; color: var(--violet); font-size: 14px; }
.src .f { font-weight:700; font-size: 14px; }
.src .f small { color: var(--muted); font-weight:600; margin-left:6px; }
.src .x { font-size: 13px; color:#444; margin-top:4px; line-height:1.6; }
.meta-line { font-size:12px; color: var(--muted); margin: 10px 0 4px; }
.empty { border:1.5px dashed #d9d5cd; border-radius: var(--r-lg); background:#fff; padding: 36px 20px; text-align:center; color: var(--muted); font-size:14px; }

/* 사이드 상자 */
[class*="st-key-faq_"] { margin-bottom: -6px; width: 100% !important; }
[class*="st-key-faq_"] .stButton, [class*="st-key-faq_"] .stButton > div, [class*="st-key-faq_"] .stTooltipHoverTarget, [class*="st-key-faq_"] .stButton button { width: 100% !important; }
[class*="st-key-faq_"] .stButton button p { font-size: 15px; }
[class*="st-key-faq_"] .stButton button > div { justify-content:flex-start !important; width:100%; }
[class*="st-key-faq_"] .stButton button p { text-align:left; }
.tip { background: var(--ink); color:#fff; padding: 20px 22px; margin-top: 24px; border-radius: var(--r-lg); }
.tip .label { color:#bdbdbd; } .tip h4 { margin: 8px 0 6px; font-size: 18px; letter-spacing:-.02em; }
.tip p { margin:0; font-size:13px; color:#d6d6d6; line-height:1.6; }

/* 자료 목록 */
.doc { display:grid; grid-template-columns: 1fr auto; align-items:center; border-bottom:1px solid var(--line); padding: 12px 0; }
.doc .name { font-weight:700; font-size: 15px; letter-spacing:-.01em; }
.doc .sub { font-size: 12px; color: var(--muted); margin-top:2px; }
.chip { font-size:11px; font-weight:700; padding:3px 9px; border-radius:999px; background: var(--violet-weak); color: var(--violet); margin-left:8px; }
.chip.gray { background:#efede8; color:#555; }
.school-note { font-size:12.5px; color: var(--muted); margin: 8px 2px 0; line-height:1.6; }
.school-note b { color: var(--ink); }

/* 대시보드 숫자 */
[data-testid="stMetric"] { background:#fff; border:1px solid var(--soft-line); border-radius: var(--r-lg); box-shadow: var(--shadow); padding: 16px 18px; }
[data-testid="stMetricValue"] { font-size: 34px !important; font-weight: 800 !important; letter-spacing: -.04em; }
[data-testid="stMetricLabel"] p { font-size: 12px !important; font-weight:700 !important; letter-spacing:.06em; text-transform: uppercase; color: var(--muted) !important; }

.foot { margin-top: 64px; border-top:1px solid var(--ink); padding-top: 14px; display:flex; justify-content:space-between; gap:16px; font-size:12px; color: var(--muted); flex-wrap:wrap; }

@media (max-width: 760px) {
  .panels, .steps { grid-template-columns: 1fr; }
  .step { margin-bottom: 14px; }
  .stats .num { font-size: 30px; }
}
</style>
"""


def esc(text: object) -> str:
    """밖에서 들어온 글을 HTML로 그리기 전에 반드시 거친다 (스크립트 삽입 방지)."""
    return html.escape(str(text), quote=True)


@st.cache_resource(show_spinner="자료를 준비하는 중입니다...")
def get_service() -> QAService:
    """서버 전체에서 한 번만 만든다. Streamlit은 클릭마다 파일을 다시 실행하기 때문이다."""
    settings = load_settings()
    service = QAService(settings, Store(settings.db_path), BM25Index(), build_generator(settings))
    if settings.school_data_dir and settings.school_data_dir.is_dir():
        service.ingest_school_dir(settings.school_data_dir)
    else:
        service.reindex()
    return service


def current_user() -> str:
    """접속 세션마다 임의 ID를 발급해 자료를 구분한다. 로그인(인증)은 아니다."""
    return st.session_state.setdefault("user_id", str(uuid.uuid4()))


# ---------------------------------------------------------------- 상단 · 소개
def render_intro(service: QAService, user: str) -> None:
    stats = service.store.stats()
    docs = service.store.list_documents(user)
    found = stats["found_rate"]
    st.markdown(
        '<div class="topbar"><div class="brand">학사<span>.</span>근거봇</div>'
        '<div class="meta">AI 프로덕트 과정 팀 프로젝트 · 근거형 문서 질의응답</div></div>',
        unsafe_allow_html=True,
    )
    left, right = st.columns([1.35, 1], gap="large")
    with left:
        st.markdown(
            '<div class="label"><b>(00)</b> 학사 규정 RAG 챗봇</div>'
            '<h1 class="hero-title">학사 규정,<br>근거까지<br><em>한 번에.</em></h1>',
            unsafe_allow_html=True,
        )
    with right:
        st.markdown(
            '<div style="height:28px"></div>'
            '<p class="hero-desc">학칙·장학 안내·학사일정 PDF 안에서만 답하고, '
            '답마다 <b>파일명과 쪽 번호</b>를 함께 보여 줍니다. 자료에 없으면 지어내지 않고 '
            '담당 부서를 안내합니다.</p>'
            '<div class="stats">'
            f'<div class="stat"><div class="num">{len(docs)}</div><div class="cap">등록된 자료</div></div>'
            f'<div class="stat"><div class="num">{stats["questions"]}</div><div class="cap">누적 질문</div></div>'
            f'<div class="stat"><div class="num">{"-" if found is None else f"{found:.0%}"}</div>'
            '<div class="cap">답변 성공률</div></div></div>',
            unsafe_allow_html=True,
        )

    st.markdown(
        '<div class="panels">'
        '<div class="panel"><div class="no">01</div><h3>학사 Q&amp;A</h3>'
        '<p>학칙·장학·학사일정을 근거로 답합니다. 근거 문장과 쪽 번호를 함께 보여 줍니다.</p>'
        '<span class="pill live">● 운영 중</span></div>'
        '<div class="panel"><div class="no">02</div><h3>내 PDF 질문</h3>'
        '<p>강의계획서·과제 안내를 올리고 그 파일 안에서만 질문합니다. 내 자료는 나만 봅니다.</p>'
        '<span class="pill live">● 운영 중</span></div>'
        '<div class="panel dark"><div class="no">03</div><h3>성적표 대조</h3>'
        '<p>성적표와 졸업요건을 비교해 부족한 학점을 계산합니다. 계산은 코드, 설명은 AI.</p>'
        '<span class="pill soon">준비 중</span></div>'
        '</div>'
        '<div class="steps">'
        '<div class="step on"><div class="n">STEP 1</div><b>질문</b><span>평소 말투 그대로, 300자 이내</span></div>'
        '<div class="step on"><div class="n">STEP 2</div><b>근거 검색</b><span>볼 수 있는 자료에서 관련 조각만</span></div>'
        '<div class="step on"><div class="n">STEP 3</div><b>답변</b><span>자료 문장으로, 출처와 함께</span></div>'
        '<div class="step"><div class="n">STEP 4</div><b>검증</b><span>숫자·문장이 근거에 있는지 (실험)</span></div>'
        '</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------- 질문하기
def school_label(key: str) -> str:
    return "전체 학교" if key == ALL_SCHOOLS else SCHOOL_NAMES.get(key, key)


def pick_school(service: QAService, user: str) -> str | None:
    """학교 선택 상자. 학교 이름이 붙은 자료가 없으면(가상 자료) 상자를 숨기고 None을 돌려준다."""
    schools = service.schools()
    if not schools:
        return None
    ordered = sorted(schools, key=lambda k: (k != DEFAULT_SCHOOL, list(SCHOOL_NAMES).index(k) if k in SCHOOL_NAMES else 99))
    options = ordered + [ALL_SCHOOLS]
    col, note_col = st.columns([1, 1.6], gap="large")
    with col:
        st.markdown('<div class="label"><b>(00)</b> 학교 선택</div>', unsafe_allow_html=True)
        choice = st.selectbox("학교", options, format_func=school_label, key="school", label_visibility="collapsed")
    docs = [d for d in service.store.list_documents(user) if d.scope == "school"]
    if choice != ALL_SCHOOLS:
        docs = [d for d in docs if d.filename.startswith(f"{choice}_")]
    names = ", ".join(esc(d.filename.split("_", 1)[1].removesuffix(".pdf").replace("_", " ")) for d in docs[:6])
    with note_col:
        st.markdown(
            f'<div style="height:22px"></div><div class="school-note"><b>{esc(school_label(choice))}</b> 자료 {len(docs)}종'
            f'{" · " + names if choice != ALL_SCHOOLS else ""}<br>각 대학 공식 홈페이지에서 {DATA_CHECKED}에 확인한 내용입니다.</div>',
            unsafe_allow_html=True,
        )
    if st.session_state.get("school_prev") not in (None, choice):
        st.session_state.pop("result", None)  # 학교를 바꾸면 이전 학교 답변은 지운다
    st.session_state["school_prev"] = choice
    return None if choice == ALL_SCHOOLS else choice


def run_ask(service: QAService, user: str, question: str, scope: str, school: str | None = None) -> None:
    st.session_state.pop("result", None)
    try:
        with st.spinner("자료에서 근거를 찾는 중입니다..."):
            st.session_state["result"] = service.ask(user, question, scope, school)
            st.session_state["asked"] = question.strip()
    except UserInputError as exc:
        st.warning(str(exc))


def render_ask(service: QAService, user: str) -> None:
    school = pick_school(service, user)
    main_col, side_col = st.columns([1.6, 1], gap="large")

    with side_col:
        st.markdown('<div class="label"><b>(FAQ)</b> 많이 묻는 질문</div>', unsafe_allow_html=True)
        with st.container(key="faq"):  # .st-key-faq 로 이 목록의 버튼만 스타일 적용
            for i, question in enumerate(FAQ_BY_SCHOOL.get(school or "", FAQ_DEFAULT), start=1):
                if st.button(f"{i:02d}　{question}", key=f"faq_{i}"):
                    st.session_state["pending"] = question
        st.markdown(
            '<div class="tip"><div class="label">TIP</div><h4>질문은 구체적으로</h4>'
            '<p>"장학금" 대신 "학과 장학금 성적 기준"처럼 물으면 근거를 더 정확히 찾습니다. '
            '답은 참고용이며, 최종 확인은 학과 사무실에서 해 주세요.</p></div>',
            unsafe_allow_html=True,
        )

    with main_col:
        st.markdown('<div class="label"><b>(01)</b> 질문하기</div>', unsafe_allow_html=True)
        with st.form("ask_form"):
            question = st.text_input("질문", max_chars=service.settings.max_question_chars,
                                     placeholder="궁금한 학사 규정을 물어보세요. 예: 휴학은 최대 몇 학기까지 할 수 있어?", label_visibility="collapsed")
            scope_col, button_col = st.columns([3, 1])
            with scope_col:
                scope = st.radio("자료 범위", list(SCOPE_LABELS), format_func=SCOPE_LABELS.get,
                                 horizontal=True, label_visibility="collapsed")
            with button_col:
                submitted = st.form_submit_button("질문하기 →", type="primary", width="stretch")

        pending = st.session_state.pop("pending", None)
        if submitted:
            run_ask(service, user, question, scope, school)
        elif pending:
            run_ask(service, user, pending, "all", school)

        result = st.session_state.get("result")
        if not result:
            st.markdown('<div class="empty">오른쪽 질문을 누르거나 직접 입력해 보세요.<br>'
                        '답과 함께 근거 파일·쪽 번호가 여기에 나옵니다.</div>', unsafe_allow_html=True)
            return
        render_result(service, user, result)


def render_result(service: QAService, user: str, result: dict) -> None:
    asked = st.session_state.get("asked", "")
    st.markdown(f'<div class="q-echo">Q. <b>{esc(asked)}</b></div>', unsafe_allow_html=True)
    css_class = "answer" if result["found"] else "answer miss"
    st.markdown(f'<div class="{css_class}">{esc(result["answer"])}</div>', unsafe_allow_html=True)

    if result["sources"]:
        rows = "".join(
            f'<div class="src"><div class="i">[{i}]</div><div>'
            f'<div class="f">{esc(s["file"])}<small>p.{esc(s["page"])}</small></div>'
            f'<div class="x">{esc(s["excerpt"])}</div></div></div>'
            for i, s in enumerate(result["sources"], start=1)
        )
        st.markdown(f'<div style="margin-top:18px" class="label"><b>(근거)</b> 출처</div>{rows}',
                    unsafe_allow_html=True)
    st.markdown(f'<div class="meta-line">응답 {result["latency_ms"]}ms · 프롬프트 {esc(result["prompt_version"])}'
                f' · 기록 #{result["log_id"]}</div>', unsafe_allow_html=True)
    render_feedback(service, user, result["log_id"])


def render_feedback(service: QAService, user: str, log_id: int) -> None:
    with st.form(f"feedback_{log_id}"):
        rate_col, comment_col, send_col = st.columns([1.9, 2, 0.9], vertical_alignment="center")
        with rate_col:
            rating = st.radio("평가", [1, -1], horizontal=True, label_visibility="collapsed",
                              format_func=lambda v: "도움이 됨" if v == 1 else "아쉬움")
        with comment_col:
            comment = st.text_input("이유", max_chars=500, placeholder="이유 (선택)",
                                    label_visibility="collapsed")
        with send_col:
            sent = st.form_submit_button("보내기", width="stretch")
        if sent:
            try:
                service.feedback(user, log_id, rating, comment)
                st.success("의견을 저장했습니다.")
            except (UserInputError, NotFoundError) as exc:
                st.warning(str(exc))


# ---------------------------------------------------------------- 내 자료
def render_documents(service: QAService, user: str) -> None:
    limits = service.settings
    docs = service.store.list_documents(user)
    mine = [d for d in docs if d.scope == "user"]

    up_col, list_col = st.columns([1, 1.4], gap="large")
    with up_col:
        st.markdown('<div class="label"><b>(02)</b> PDF 올리기</div>', unsafe_allow_html=True)
        st.progress(len(mine) / limits.max_files_per_user,
                    text=f"내 자료 {len(mine)} / {limits.max_files_per_user}개")
        with st.form("upload_form", clear_on_submit=True):
            uploaded = st.file_uploader("PDF 파일", type=["pdf"], label_visibility="collapsed")
            if st.form_submit_button("올리기 →", type="primary"):
                if uploaded is None:
                    st.warning("파일을 먼저 선택해 주세요.")
                else:
                    try:
                        doc = service.upload(user, uploaded.name, uploaded.getvalue())
                        st.success(f"올렸습니다: {doc.filename} ({doc.pages}쪽)")
                        st.rerun()
                    except UserInputError as exc:
                        st.warning(str(exc))
        st.caption(f"텍스트 PDF만 · {limits.max_upload_mb}MB · {limits.max_pages}쪽 이하. "
                   "새로고침하면 새 사용자로 바뀌어 올린 자료가 보이지 않습니다. 개인정보가 든 파일은 올리지 마세요.")

    with list_col:
        st.markdown(f'<div class="label"><b>(목록)</b> 자료 {len(docs)}개</div>', unsafe_allow_html=True)
        for doc in docs:
            name_col, action_col = st.columns([5, 1])
            chip = '<span class="chip gray">학교</span>' if doc.scope == "school" else '<span class="chip">내 자료</span>'
            name_col.markdown(f'<div class="doc"><div><div class="name">{esc(doc.filename)}{chip}</div>'
                              f'<div class="sub">{doc.pages}쪽</div></div></div>', unsafe_allow_html=True)
            if doc.scope == "user" and action_col.button("삭제", key=f"delete_{doc.id}"):
                try:
                    service.delete(user, doc.id)
                except NotFoundError as exc:
                    st.warning(str(exc))
                else:
                    st.rerun()


# ---------------------------------------------------------------- 대시보드
def render_stats(service: QAService) -> None:
    stats = service.store.stats()

    def percent(value: float | None) -> str:
        return "-" if value is None else f"{value:.0%}"

    st.markdown('<div class="label"><b>(03)</b> 운영 지표</div>', unsafe_allow_html=True)
    columns = st.columns(4)
    columns[0].metric("질문 수", stats["questions"])
    columns[1].metric("평균 응답", f"{stats['avg_latency_ms']}ms")
    columns[2].metric("도움이 됨", percent(stats["helpful_rate"]))
    columns[3].metric("찾지 못함", percent(stats["not_found_rate"]))
    if stats["daily"]:
        st.markdown('<div class="label" style="margin-top:28px"><b>(추이)</b> 날짜별 질문 수</div>',
                    unsafe_allow_html=True)
        st.bar_chart(stats["daily"], x="date", y="questions", x_label="날짜", y_label="질문 수", color="#6d28d9", height=240)
    if stats["by_prompt_version"]:
        st.markdown('<div class="label" style="margin-top:20px"><b>(비교)</b> 프롬프트 버전별</div>',
                    unsafe_allow_html=True)
        st.dataframe(stats["by_prompt_version"], hide_index=True, width="stretch")
    st.caption("표본이 적을 때는 비율을 조심해서 해석하세요. 질문 원문은 대시보드에 표시하지 않습니다.")


def main() -> None:
    st.set_page_config(page_title="학사.근거봇 · 근거형 문서 질의응답", page_icon="📄", layout="wide")
    # 빈 줄이 있으면 Streamlit이 마크다운 문단으로 끊어 읽어 <style>이 깨지므로 빈 줄을 뺀다.
    st.markdown("\n".join(line for line in CSS.splitlines() if line.strip()), unsafe_allow_html=True)
    try:
        service = get_service()
    except Exception:  # 설정 오류의 상세 내용은 화면이 아니라 서버 로그에만 남긴다.
        log.exception("서비스 초기화 실패")
        st.error("서비스를 시작하지 못했습니다. 관리자는 앱 로그와 Secrets 설정을 확인해 주세요.")
        st.stop()

    user = current_user()
    render_intro(service, user)
    ask_tab, documents_tab, stats_tab = st.tabs(["질문하기", "내 자료", "대시보드"])
    with ask_tab:
        render_ask(service, user)
    with documents_tab:
        render_documents(service, user)
    with stats_tab:
        render_stats(service)
    st.markdown(
        '<div class="foot"><span>학교 자료는 각 대학 공식 홈페이지 내용을 옮긴 것입니다(확인일 2026-12-16). 학사 기준은 바뀔 수 있습니다.</span>'
        '<span>답변은 참고용 · 최종 확인은 학교 공지와 학과 사무실</span></div>',
        unsafe_allow_html=True,
    )


main()
