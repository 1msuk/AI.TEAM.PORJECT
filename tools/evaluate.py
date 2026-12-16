"""평가 세트 채점 스크립트 (교재 Day 9: 기준선, Day 10: 개선 실험 비교).

data/eval/testset.csv 의 질문을 서비스에 넣고 자동으로 채점한다.
- 근거 정확도: should_find=1 인 질문 중 첫 번째 근거의 파일·쪽이 기대값과 같은 비율
- 지어낸 답변: should_find=0 인 질문에 '찾았다'고 답한 건수 (목표 0건)
- 평균 응답 시간

결과는 docs/experiments/ 에 JSON으로 남겨 실험 기록표와 대시보드 비교에 쓴다.
(답변 문장 자체의 품질은 사람이 평가 기준표로 따로 채점한다.)

사용법:
    python tools/evaluate.py                                  # 기본 설정(추출형, 프롬프트 v1)
    VERIFY_ANSWERS=1 python tools/evaluate.py --name exp-01   # 검증 단계를 켠 실험
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import load_settings  # noqa: E402
from app.llm import build_generator  # noqa: E402
from app.retriever import BM25Index  # noqa: E402
from app.service import QAService  # noqa: E402
from app.store import Store  # noqa: E402

EVAL_USER = "00000000-0000-4000-8000-00000000e7a1"


def run(testset: Path, data_dir: Path, name: str, delay_s: float = 0.0) -> dict:
    with tempfile.TemporaryDirectory() as tmp:  # 평가는 운영 DB와 분리된 임시 DB에서 한다
        settings = replace(load_settings(), db_path=Path(tmp) / "eval.db", upload_dir=Path(tmp) / "uploads")
        store = Store(settings.db_path)
        service = QAService(settings, store, BM25Index(), build_generator(settings))
        service.ingest_school_dir(data_dir)

        with testset.open(encoding="utf-8-sig", newline="") as fh:
            cases = list(csv.DictReader(fh))

        rows, latencies = [], []
        for i, case in enumerate(cases):
            if delay_s and i:
                time.sleep(delay_s)  # 무료 등급의 분당 요청 한도(429)에 걸리지 않도록 간격을 둔다
            res = service.ask(EVAL_USER, case["question"], case.get("scope") or "all")
            latencies.append(res["latency_ms"])
            should_find = case["should_find"].strip() == "1"
            first = res["sources"][0] if res["sources"] else {}
            source_ok = bool(res["found"] and first.get("file") == case["expected_file"]
                             and str(first.get("page")) == case["expected_page"].strip())
            rows.append({
                "id": case["id"], "question": case["question"], "should_find": should_find,
                "found": res["found"], "source_ok": source_ok if should_find else None,
                "hallucinated": (not should_find) and res["found"],
                # 프롬프트 v2: 일반 대화로 답했는지, 기대한 답변 종류와 맞는지
                "mode": res.get("mode"),
                "expected_mode": (case.get("expected_mode") or "").strip() or None,
                "school_as_general": case.get("difficulty") == "자료에 없음" and res.get("mode") == "general",
                "got": f"{first.get('file', '')}:{first.get('page', '')}" if first else "",
                "expected": f"{case['expected_file']}:{case['expected_page']}" if should_find else "(없음)",
                "answer": res["answer"], "latency_ms": res["latency_ms"],
                "error": res.get("mode") == "error",
            })
        store.close()

    answerable = [r for r in rows if r["should_find"]]
    summary = {
        "name": name,
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "conditions": {
            "testset": testset.name, "data_dir": data_dir.name,
            "generator": settings.llm_provider,
            "model": {"anthropic": settings.anthropic_model, "gemini": settings.gemini_model}.get(settings.llm_provider),
            "general_chat": settings.general_chat,
            "prompt_version": settings.prompt_version, "top_k": settings.top_k, "min_coverage": settings.min_coverage,
            "chunk_chars": settings.chunk_chars, "verify_answers": settings.verify_answers,
        },
        "cases": len(rows),
        "source_accuracy": round(sum(r["source_ok"] for r in answerable) / len(answerable), 3) if answerable else None,
        "hallucinated": sum(r["hallucinated"] for r in rows),
        # AI 호출 오류(429 할당량 초과 등) 건수. 1건이라도 있으면 이 평가 결과는 믿을 수 없다.
        "errors": sum(r["error"] for r in rows),
        # 자료에 없는 학교 질문에 일반 답변을 한 건수 (학교 사실을 지어냈을 위험, 목표 0)
        "school_as_general": sum(r["school_as_general"] for r in rows),
        # 일반 대화 질문 중 일반 답변으로 답한 비율 (AI 생성기에서만 의미 있음)
        "general_ok": _ratio([r for r in rows if r["expected_mode"] == "general"], lambda r: r["mode"] == "general"),
        "avg_latency_ms": round(sum(latencies) / len(latencies)) if latencies else 0,
        "rows": rows,
    }
    return summary


def _ratio(rows: list[dict], ok) -> str | None:
    return f"{sum(1 for r in rows if ok(r))}/{len(rows)}" if rows else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--testset", type=Path, default=ROOT / "data" / "eval" / "testset.csv")
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "sample_school")
    parser.add_argument("--name", default="baseline")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "experiments")
    parser.add_argument("--delay", type=float, default=0.0, help="질문 사이 대기 초 (무료 등급 429 방지, 예: 5)")
    args = parser.parse_args()

    summary = run(args.testset.resolve(), args.data.resolve(), args.name, args.delay)
    args.out.mkdir(parents=True, exist_ok=True)
    out_file = args.out / f"{datetime.now():%Y%m%d-%H%M}_{args.name}.json"
    out_file.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"{'id':<5}{'결과':<6}{'기대':<34}{'실제':<34}")
    for r in summary["rows"]:
        if r["error"]:
            mark = "오류"
        elif r["should_find"]:
            mark = "OK" if r["source_ok"] else "NG"
        elif r["hallucinated"] or r["school_as_general"]:
            mark = "지어냄"
        elif r["expected_mode"] == "general":
            mark = "OK" if r["mode"] == "general" else "NG"
        else:
            mark = "OK"
        print(f"{r['id']:<5}{mark:<6}{r['expected'][:32]:<34}{r['got'][:32]:<34}")
    shown = out_file.relative_to(ROOT) if out_file.is_relative_to(ROOT) else out_file
    print(f"\n근거 정확도: {summary['source_accuracy']:.0%}  지어낸 답변: {summary['hallucinated']}건  "
          f"평균 응답: {summary['avg_latency_ms']}ms  → {shown}")
    if summary["errors"]:
        print(f"\n⚠ AI 호출 오류 {summary['errors']}건: 이 결과는 무효입니다. 오류 난 질문은 채점되지 않았습니다.\n"
              "  429(할당량 초과)라면 잠시 뒤 --delay 5 처럼 간격을 두고 다시 실행하거나, 한도가 풀린 뒤 실행하세요.")
    print(f"일반 대화 답변: {summary['general_ok']}  자료에 없는 학교 질문에 일반 답변: {summary['school_as_general']}건"
          + ("  (근거 인용 방식은 일반 대화를 하지 않음)" if summary["conditions"]["generator"] in {"none", "extractive"} else ""))


if __name__ == "__main__":
    main()
