"""Gemini 답변 생성기 테스트. 실제 API는 부르지 않고 가짜 응답(MockTransport)으로 확인한다."""

from __future__ import annotations

import json
from dataclasses import replace

import httpx
import pytest

from app.config import Settings
from app.llm import GenerationError, GeminiGenerator, build_generator
from app.retriever import BM25Index, IndexedChunk


def _hits():
    index = BM25Index()
    index.rebuild([IndexedChunk(1, "d1", "a.pdf", 2, "수강 정정 기간은 3월 4일부터 3월 8일까지이다.")])
    return index.search("수강 정정", {"d1"}, top_k=1)


def _gemini(handler, model: str = "test-model") -> GeminiGenerator:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GeminiGenerator("test-key", model, "system prompt", client=client)


def _reply(*parts: dict) -> httpx.Response:
    return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": list(parts)}}]})


def test_gemini_sends_key_in_header_and_parses_reply():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.read().decode())
        return _reply({"text": "3월 4일부터 3월 8일까지입니다. [1]"})

    out = _gemini(handler).generate("수강 정정 언제야", _hits())
    assert out.found and out.cited == [1] and "[" not in out.text
    assert seen["url"].endswith("/models/test-model:generateContent")
    assert "key=" not in seen["url"]  # 키가 주소에 남지 않는다
    assert seen["headers"]["x-goog-api-key"] == "test-key"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "system prompt"
    user_text = seen["body"]["contents"][0]["parts"][0]["text"]
    assert "[참고 자료]" in user_text and "a.pdf" in user_text and "수강 정정 언제야" in user_text


def test_gemini_skips_thought_parts():
    out = _gemini(lambda r: _reply({"text": "생각 중...", "thought": True}, {"text": "3월 4일부터입니다. [1]"})).generate(
        "질문", _hits())
    assert out.text == "3월 4일부터입니다."


def test_gemini_not_found_is_passed_through():
    out = _gemini(lambda r: _reply({"text": "NOT_FOUND"})).generate("기숙사 통금", _hits())
    assert out.found is False and out.text == ""


@pytest.mark.parametrize("response, message", [
    (httpx.Response(429, json={"error": {"status": "RESOURCE_EXHAUSTED"}}), "429"),
    (httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}), "SAFETY"),
    (httpx.Response(200, text="not json"), "해석"),
])
def test_gemini_errors_become_generation_error(response, message):
    with pytest.raises(GenerationError, match=message):
        _gemini(lambda r: response).generate("질문", _hits())


def test_gemini_requires_key():
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        GeminiGenerator("", "m", "s")


def test_build_generator_selects_gemini():
    settings = replace(Settings(), llm_provider="gemini", gemini_api_key="k", gemini_model="m")
    gen = build_generator(settings)
    assert gen.name == "gemini" and gen.model == "m"
