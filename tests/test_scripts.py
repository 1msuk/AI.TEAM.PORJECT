"""자료 수집·평가 스크립트 테스트 (네트워크 없이 MockTransport 사용)."""

from __future__ import annotations

import csv
import importlib.util
from pathlib import Path

import httpx

from conftest import ROOT, SAMPLE_DIR


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(module)
    return module


def test_collect_saves_pdfs_and_manifest(tmp_path: Path):
    collect = _load("collect_pdfs")
    pdf = (SAMPLE_DIR / "교내장학금_안내.pdf").read_bytes()
    sources = tmp_path / "sources.csv"
    sources.write_text(
        "url,publisher,title,note\n"
        "# 주석 줄은 건너뜀,,,\n"
        "https://school.example/a.pdf,예시대학교,장학금 안내,\n"
        "https://school.example/login,예시대학교,로그인 페이지,\n"
        "https://school.example/missing.pdf,예시대학교,없는 파일,\n",
        encoding="utf-8",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/a.pdf":
            return httpx.Response(200, content=pdf)
        if request.url.path == "/login":
            return httpx.Response(200, content=b"<html>login</html>")
        return httpx.Response(404)

    results = collect.collect(sources, tmp_path / "raw", delay_s=0, client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert [r["status"] for r in results] == ["ok", "fail", "fail"]
    saved = list((tmp_path / "raw").glob("*.pdf"))
    assert len(saved) == 1 and saved[0].name.startswith("예시대학교_장학금_안내_")
    with (tmp_path / "raw" / "manifest.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 3 and rows[0]["sha256"]


def test_evaluate_baseline_has_no_hallucination():
    evaluate = _load("evaluate")
    summary = evaluate.run(ROOT / "data" / "eval" / "testset.csv", SAMPLE_DIR, "pytest")
    assert summary["cases"] == 24  # 학사 질문 21개 + 일반 대화 3개 (g01~g03)
    assert summary["school_as_general"] == 0
    assert summary["hallucinated"] == 0
    assert summary["source_accuracy"] >= 0.75  # 기준선 76% (13/17, 2026-12-16 q21 추가). 내려가면 회귀로 본다


def test_evaluate_marks_ai_errors_as_invalid(monkeypatch):
    """AI가 429 등으로 실패하면 '찾지 못함'이 통과(OK)처럼 보이지 않고 오류로 집계된다."""
    evaluate = _load("evaluate")
    from app.llm import GenerationError

    class Broken:
        name = "broken"

        def generate(self, question, hits):
            raise GenerationError("AI 서버 오류: HTTP 429")

    monkeypatch.setattr(evaluate, "build_generator", lambda settings: Broken())
    summary = evaluate.run(ROOT / "data" / "eval" / "testset.csv", SAMPLE_DIR, "pytest-error")
    assert summary["errors"] == summary["cases"]
    assert all(r["error"] for r in summary["rows"])
