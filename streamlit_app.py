"""Streamlit 화면 (Streamlit Community Cloud 배포용 메인 파일).

실행:  streamlit run streamlit_app.py

FastAPI 서버(backend/app/main.py)와 같은 QAService를 직접 호출한다.
검색·답변·저장 로직은 backend/app에만 두고, 이 파일은 화면만 맡는다.
비밀 값은 코드에 쓰지 않고 Streamlit Secrets(환경변수)로만 받는다.
"""

from __future__ import annotations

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


def render_ask(service: QAService, user: str) -> None:
    with st.form("ask_form"):
        question = st.text_input("질문", max_chars=service.settings.max_question_chars,
                                 placeholder="예: 수강신청 기간이 언제야?")
        scope = st.radio("자료 범위", list(SCOPE_LABELS), format_func=SCOPE_LABELS.get, horizontal=True)
        submitted = st.form_submit_button("질문하기", type="primary")

    if submitted:
        st.session_state.pop("result", None)
        try:
            with st.spinner("자료에서 근거를 찾는 중입니다..."):
                st.session_state["result"] = service.ask(user, question, scope)
        except UserInputError as exc:
            st.warning(str(exc))

    result = st.session_state.get("result")
    if not result:
        return

    # 문서·모델에서 온 글은 마크다운으로 해석하지 않도록 st.text로 보여 준다.
    with st.container(border=True):
        st.text(result["answer"])
    for source in result["sources"]:
        with st.container(border=True):
            st.text(f"근거: {source['file']} {source['page']}쪽")
            st.text(source["excerpt"])
    st.caption(f"응답 시간 {result['latency_ms']}ms · 프롬프트 {result['prompt_version']}")
    render_feedback(service, user, result["log_id"])


def render_feedback(service: QAService, user: str, log_id: int) -> None:
    with st.form(f"feedback_{log_id}"):
        rating = st.radio("답변이 도움이 되었나요?", [1, -1], horizontal=True,
                          format_func=lambda v: "도움이 됨" if v == 1 else "아쉬움")
        comment = st.text_input("이유 (선택)", max_chars=500)
        if st.form_submit_button("의견 보내기"):
            try:
                service.feedback(user, log_id, rating, comment)
                st.success("의견을 저장했습니다.")
            except (UserInputError, NotFoundError) as exc:
                st.warning(str(exc))


def render_documents(service: QAService, user: str) -> None:
    limits = service.settings
    st.caption(f"텍스트 PDF만 가능 · {limits.max_upload_mb}MB, {limits.max_pages}쪽 이하 · "
               f"최대 {limits.max_files_per_user}개")
    st.info("새로고침하면 새 사용자로 바뀌어 올린 자료가 보이지 않습니다. 개인정보가 든 파일은 올리지 마세요.")
    with st.form("upload_form", clear_on_submit=True):
        uploaded = st.file_uploader("PDF 파일", type=["pdf"])
        if st.form_submit_button("올리기"):
            if uploaded is None:
                st.warning("파일을 먼저 선택해 주세요.")
            else:
                try:
                    doc = service.upload(user, uploaded.name, uploaded.getvalue())
                    st.success(f"올렸습니다: {doc.filename} ({doc.pages}쪽)")
                except UserInputError as exc:
                    st.warning(str(exc))

    for doc in service.store.list_documents(user):
        name_col, action_col = st.columns([5, 1])
        label = "학교" if doc.scope == "school" else "내 자료"
        name_col.text(f"[{label}] {doc.filename} ({doc.pages}쪽)")
        if doc.scope == "user" and action_col.button("삭제", key=f"delete_{doc.id}"):
            try:
                service.delete(user, doc.id)
            except NotFoundError as exc:
                st.warning(str(exc))
            else:
                st.rerun()


def render_stats(service: QAService) -> None:
    stats = service.store.stats()

    def percent(value: float | None) -> str:
        return "-" if value is None else f"{value:.0%}"

    columns = st.columns(4)
    columns[0].metric("질문 수", stats["questions"])
    columns[1].metric("평균 응답 시간", f"{stats['avg_latency_ms']}ms")
    columns[2].metric("도움이 됨", percent(stats["helpful_rate"]))
    columns[3].metric("찾지 못함", percent(stats["not_found_rate"]))
    if stats["daily"]:
        st.bar_chart(stats["daily"], x="date", y="questions", x_label="날짜", y_label="질문 수")
    if stats["by_prompt_version"]:
        st.dataframe(stats["by_prompt_version"], hide_index=True)


def main() -> None:
    st.set_page_config(page_title="근거형 문서 질의응답", page_icon="📄")
    st.title("근거형 문서 질의응답")
    st.caption("등록된 자료 안에서만 답하고 파일명과 쪽 번호를 함께 보여 줍니다. "
               "기본 자료는 가상대학교 자료이며 실제 학교 기준이 아닙니다.")
    try:
        service = get_service()
    except Exception:  # 설정 오류의 상세 내용은 화면이 아니라 서버 로그에만 남긴다.
        log.exception("서비스 초기화 실패")
        st.error("서비스를 시작하지 못했습니다. 관리자는 앱 로그와 Secrets 설정을 확인해 주세요.")
        st.stop()

    user = current_user()
    ask_tab, documents_tab, stats_tab = st.tabs(["질문하기", "내 자료", "대시보드"])
    with ask_tab:
        render_ask(service, user)
    with documents_tab:
        render_documents(service, user)
    with stats_tab:
        render_stats(service)


main()
