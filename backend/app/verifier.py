"""답변 검증 (Day 10 실험용).

답변의 문장마다 근거 조각에 실제로 들어 있는 내용인지 확인한다.
- 숫자(날짜, 학점, 평점)는 근거에 똑같이 있어야 한다. 틀리면 피해가 큰 값이기 때문이다.
- 단어는 문장 토큰의 일정 비율 이상이 근거에 있어야 한다.

지금은 규칙 기반 검증기다. 'AI 검증 에이전트'로 바꿀 때도 verify()의 입출력만 지키면 된다.
"""

from __future__ import annotations

from dataclasses import dataclass

from .text import numbers_in, split_sentences, tokenize


@dataclass(frozen=True)
class Verification:
    passed: bool
    unsupported: list[str]


def verify(answer: str, source_texts: list[str], min_overlap: float = 0.6) -> Verification:
    source = " ".join(source_texts)
    source_tokens = set(tokenize(source))
    source_numbers = numbers_in(source)
    unsupported: list[str] = []
    for sentence in split_sentences(answer):
        tokens = set(tokenize(sentence))
        if not tokens:
            continue
        overlap = len(tokens & source_tokens) / len(tokens)
        missing_numbers = numbers_in(sentence) - source_numbers
        if overlap < min_overlap or missing_numbers:
            unsupported.append(sentence)
    return Verification(passed=not unsupported, unsupported=unsupported)
