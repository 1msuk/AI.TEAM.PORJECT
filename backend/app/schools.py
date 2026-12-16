"""학교 이름 알아듣기.

학교 자료 파일명 앞부분('대구가톨릭대_휴학복학_안내.pdf' → '대구가톨릭대')이 학교 키다.
학생들은 "대가대", "계대", "경대"처럼 줄여 부르므로, 질문에 나온 학교 이름을 키로 바꾼다.
"""

from __future__ import annotations

import re

# 학교 키 -> 학생들이 부르는 이름들. 키 자체도 이름으로 친다.
SCHOOL_ALIASES: dict[str, tuple[str, ...]] = {
    "대구가톨릭대": ("대구가톨릭대학교", "대구가톨릭대", "대구가톨릭", "대구가대", "대가대", "가톨릭대", "DCU"),
    "경북대": ("경북대학교", "경북대", "경대", "KNU"),
    "영남대": ("영남대학교", "영남대", "영대"),
    "계명대": ("계명대학교", "계명대", "계대"),
    "대구대": ("대구대학교", "대구대"),
    "금오공대": ("금오공과대학교", "금오공과대", "금오공대", "금오공"),
}

_HANGUL = "가-힣"


def _pattern(alias: str) -> re.Pattern:
    # 두 글자 줄임말(경대, 영대, 계대)은 "단계대로"처럼 단어 중간에 잘못 걸리기 쉬워
    # 앞에 한글이 붙어 있지 않을 때만 인정한다. 세 글자 이상은 어디에 있든 인정한다 ("난대가대야").
    if len(alias) <= 2:
        return re.compile(rf"(?<![{_HANGUL}]){re.escape(alias)}", re.IGNORECASE)
    return re.compile(re.escape(alias), re.IGNORECASE)


_PATTERNS = [(key, _pattern(a)) for key, aliases in SCHOOL_ALIASES.items() for a in sorted(aliases, key=len, reverse=True)]


def detect_school(text: str, available: set[str] | None = None) -> str | None:
    """질문에 나온 학교 키를 돌려준다. 없거나 두 학교 이상이 나오면 None (어느 쪽인지 정하지 않음)."""
    found = {key for key, pat in _PATTERNS if pat.search(text or "")}
    if available is not None:
        found &= available
    return found.pop() if len(found) == 1 else None
