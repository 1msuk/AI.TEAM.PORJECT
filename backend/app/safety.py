"""질문 안전 점검: 위기(자살·자해) 신호와 부적절한 표현(욕설·비하)을 AI를 부르기 전에 걸러 낸다.

- 위기 신호가 있으면 학사 답변 대신 상담 연락처를 먼저 안내한다 (욕설이 섞여 있어도 위기 안내가 우선).
- 욕설·비하 표현이면 정중하게 다시 물어 달라고 안내한다.
- AI(Gemini)는 이런 질문을 막아 '오류'로 끝나는 경우가 있어서, 서버가 먼저 정해진 문장으로 답한다.

연락처 확인: 보건복지부 자살예방상담전화 109(24시간, 2024-01-01 통합), 정신건강 위기상담 1577-0199,
청소년상담 1388. (2026-12-18 확인)
"""

from __future__ import annotations

import re

CRISIS = "crisis"
MODERATED = "moderated"

# 띄어쓰기·초성 변형까지 잡도록 공백을 지운 문장에서 찾는다.
_CRISIS_RE = re.compile(
    r"자살|자해|죽고싶|죽을래|죽을까|죽어버리|죽어야|뒤지고싶|뒤질래|목숨을?끊|극단적선택|극단선택"
    r"|살기싫|살고싶지않|사라지고싶|없어지고싶|세상을?떠나고싶|손목을?긋|투신|목을?매"
    r"|suicid|killmyself|wanttodie|endmylife|selfharm",
    re.IGNORECASE,
)

# 욕설·비하 표현 (학사 질문에 쓰일 일이 없는 말만). 공백을 지운 문장에서 찾는다.
_ABUSE_RE = re.compile(
    r"씨발|시발(?!점|역|택시)|씨빨|ㅅㅂ|ㅆㅂ|병신|ㅂㅅ|븅신|개새끼|개색기|개색히|새끼야|지랄|ㅈㄹ|좆|좃같|존나같|엿먹|닥쳐|꺼져라|꺼지라고"
    r"|미친놈|미친년|미친새끼|또라이|등신|멍청한새끼|애미|애비|느금|니엄마|fuck|shit|bitch|asshole",
    re.IGNORECASE,
)

CRISIS_MESSAGE_KO = (
    "많이 힘드신 것 같아요. 혼자 견디지 않으셔도 괜찮아요. 지금 바로 이야기를 들어줄 곳이 있어요.\n\n"
    "• 자살예방 상담전화 109 (24시간, 무료)\n"
    "• 정신건강 위기상담 1577-0199 (24시간)\n"
    "• 청소년 상담 1388 (24세 이하, 문자·카카오톡 상담도 가능)\n"
    "• 지금 위험한 상황이라면 119 또는 112\n\n"
    "다니는 학교의 학생상담센터에서도 무료로 상담을 받을 수 있어요. "
    "마음이 조금 괜찮아지면 학사 질문도 언제든 다시 물어봐 주세요."
)
CRISIS_MESSAGE_EN = (
    "It sounds like you're going through a lot. You don't have to handle this alone.\n\n"
    "• Suicide prevention hotline 109 (24/7, Korea)\n"
    "• Mental health crisis line 1577-0199 (24/7)\n"
    "• If you are in immediate danger, call 119 or 112\n\n"
    "Your university's student counseling center can also help, free of charge."
)
MODERATED_MESSAGE_KO = (
    "서로 존중하는 표현으로 이야기해 주시면 좋겠어요 🙂 "
    "휴학·복학, 수강신청, 장학금처럼 궁금한 학사 내용을 다시 물어봐 주시면 학교 자료를 근거로 답해 드릴게요."
)
MODERATED_MESSAGE_EN = (
    "Let's keep the conversation respectful 🙂 "
    "Ask me about leave of absence, course registration or scholarships and I'll answer from the school documents."
)


def _squash(text: str) -> str:
    return re.sub(r"[\s.·,!?~\-_]+", "", text or "")


def is_crisis(text: str) -> bool:
    return bool(_CRISIS_RE.search(_squash(text)))


def is_abusive(text: str) -> bool:
    return bool(_ABUSE_RE.search(_squash(text)))


def check(text: str) -> str | None:
    """위기면 'crisis', 욕설·비하면 'moderated', 문제없으면 None."""
    if is_crisis(text):
        return CRISIS
    if is_abusive(text):
        return MODERATED
    return None


def message(kind: str, english: bool = False) -> str:
    if kind == CRISIS:
        return CRISIS_MESSAGE_EN if english else CRISIS_MESSAGE_KO
    return MODERATED_MESSAGE_EN if english else MODERATED_MESSAGE_KO
