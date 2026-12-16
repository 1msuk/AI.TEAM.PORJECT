"""답변 생성기.

- ExtractiveGenerator: API 키 없이 근거 조각에서 질문과 가장 맞는 문장을 그대로 골라 답한다.
  지어낼 수 없으므로 평가의 기준선과 키 없는 시연에 쓴다.
- AnthropicGenerator: Claude API로 근거 조각만 보고 답을 쓴다. 키는 서버 환경변수에서만 읽는다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx

from .retriever import SearchHit
from .text import split_sentences, tokenize

META_MARKS = ("문서:", "출처:", "확인일:", "주의:")
# "2. 처리 상태"처럼 번호로 시작하고 문장으로 끝나지 않는 줄은 소제목이다.
_HEADING_RE = re.compile(r"^\d+\.\s+\D")

NOT_FOUND_TOKEN = "NOT_FOUND"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"


class GenerationError(RuntimeError):
    """AI 호출 실패. 로그에는 원인만 남기고 키·요청 본문은 남기지 않는다."""


@dataclass(frozen=True)
class Generated:
    text: str          # 사용자에게 보여 줄 답변 (근거 없음이면 빈 문자열)
    found: bool
    cited: list[int]   # 답변이 인용한 근거 번호 (1부터)


class Generator(Protocol):
    name: str

    def generate(self, question: str, hits: list[SearchHit]) -> Generated: ...


def load_prompt(prompts_dir: Path, version: str) -> str:
    path = prompts_dir / f"{version}.txt"
    if not path.is_file():
        raise FileNotFoundError(f"프롬프트 파일이 없습니다: {path}")
    return path.read_text(encoding="utf-8")


def format_context(hits: list[SearchHit]) -> str:
    return "\n\n".join(
        f"[{i}] 파일: {h.chunk.filename} / {h.chunk.page}쪽\n{h.chunk.text}" for i, h in enumerate(hits, start=1)
    )


class ExtractiveGenerator:
    name = "extractive"

    def __init__(self, max_sentences: int = 2) -> None:
        self.max_sentences = max_sentences

    def generate(self, question: str, hits: list[SearchHit]) -> Generated:
        q = set(tokenize(question, drop_stopwords=True))
        scored: list[tuple[float, int, int, str]] = []  # (점수, 근거 번호, 문장 순서, 문장)
        for i, hit in enumerate(hits, start=1):
            for order, sentence in enumerate(split_sentences(hit.chunk.text)):
                # 안내 문구, 마침표 없이 끝나는 짧은 줄(제목)은 답변 문장에서 뺀다
                if sentence.startswith("※") or len(sentence) < 8 or (len(sentence) < 25 and not sentence.endswith(".")):
                    continue
                # 자료 머리말의 출처·확인일 줄은 근거 표시용이지 답이 아니다
                if any(mark in sentence for mark in META_MARKS):
                    continue
                if _HEADING_RE.match(sentence) and not sentence.endswith("."):
                    continue
                s_tokens = set(tokenize(sentence))
                overlap = len(q & s_tokens) / (len(q) or 1)
                # 앞 순위 근거를 약간 우대해 질문과 가장 관련 있는 조각의 문장을 고른다
                scored.append((overlap - 0.05 * (i - 1), i, order, sentence))
        scored.sort(key=lambda s: s[0], reverse=True)
        if not scored or scored[0][0] < 0.3:
            return Generated("", False, [])
        best = scored[0][0]
        picked = [s for s in scored if s[0] >= best * 0.7][: self.max_sentences]
        picked.sort(key=lambda s: (s[1], s[2]))  # 원문 순서대로 읽히게
        return Generated(" ".join(s[3] for s in picked), True, sorted({s[1] for s in picked}))


class AnthropicGenerator:
    name = "anthropic"

    def __init__(self, api_key: str, model: str, system_prompt: str, timeout_s: float = 20.0,
                 client: httpx.Client | None = None) -> None:
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY가 설정되지 않았습니다.")
        self._headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        self.model, self.system_prompt = model, system_prompt
        self._client = client or httpx.Client(timeout=timeout_s)

    def generate(self, question: str, hits: list[SearchHit]) -> Generated:
        body = {
            "model": self.model,
            "max_tokens": 400,
            "temperature": 0,
            "system": self.system_prompt,
            "messages": [{"role": "user", "content": f"[참고 자료]\n{format_context(hits)}\n\n[질문]\n{question}"}],
        }
        try:
            resp = self._client.post(ANTHROPIC_URL, headers=self._headers, json=body)
        except httpx.HTTPError as exc:
            raise GenerationError(f"AI 서버 연결 실패: {type(exc).__name__}") from exc
        if resp.status_code != 200:
            raise GenerationError(f"AI 서버 오류: HTTP {resp.status_code}")
        try:
            text = "".join(b.get("text", "") for b in resp.json().get("content", []) if b.get("type") == "text").strip()
        except ValueError as exc:
            raise GenerationError("AI 응답을 해석할 수 없습니다.") from exc
        return parse_model_answer(text, len(hits))


_CITE_RE = re.compile(r"\[(\d+)\]")


def parse_model_answer(text: str, n_hits: int) -> Generated:
    if not text or NOT_FOUND_TOKEN in text:
        return Generated("", False, [])
    cited = sorted({int(m) for m in _CITE_RE.findall(text) if 1 <= int(m) <= n_hits})
    clean = _CITE_RE.sub("", text).strip()
    return Generated(clean, True, cited)


def build_generator(settings) -> Generator:  # settings: config.Settings
    if settings.llm_provider == "anthropic":
        prompt = load_prompt(settings.prompts_dir, settings.prompt_version)
        return AnthropicGenerator(settings.anthropic_api_key or "", settings.anthropic_model, prompt,
                                  settings.llm_timeout_s)
    if settings.llm_provider in {"none", "extractive"}:
        return ExtractiveGenerator()
    raise ValueError(f"지원하지 않는 LLM_PROVIDER: {settings.llm_provider}")
