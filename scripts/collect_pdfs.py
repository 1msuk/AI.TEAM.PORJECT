"""학교 공개 자료 PDF 수집 스크립트 (교재 Day 5: 출처·허락 확인, 파일명에 출처·날짜).

data/sources.csv 에 적은 주소에서 PDF를 내려받아 data/raw/ 에 저장하고,
출처·수집일·해시를 data/raw/manifest.csv 에 기록한다.
원본(data/raw/)은 커밋하지 않는다. 확인을 마친 파일만 data/school/ 로 옮겨 서비스에 적재한다.

사용법:
    python scripts/collect_pdfs.py                       # data/sources.csv 사용
    python scripts/collect_pdfs.py --sources my.csv --delay 2

sources.csv 열: url,publisher,title,note
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 20 * 1024 * 1024
USER_AGENT = "AI-TEAM-PORJECT-edu-collector/1.0 (education project; contact via GitHub repo)"


def safe_name(text: str) -> str:
    """파일명에 쓸 수 없는 문자를 바꾼다. 글자·숫자·공백·._- 만 남긴다."""
    text = re.sub(r"[^\w\s.\-가-힣]", "", text, flags=re.UNICODE).strip()
    return re.sub(r"\s+", "_", text)[:80] or "document"


def download(client: httpx.Client, url: str) -> bytes:
    with client.stream("GET", url) as resp:
        resp.raise_for_status()
        chunks, size = [], 0
        for chunk in resp.iter_bytes():
            size += len(chunk)
            if size > MAX_BYTES:
                raise ValueError(f"파일이 너무 큽니다 (>{MAX_BYTES // 1024 // 1024}MB)")
            chunks.append(chunk)
    data = b"".join(chunks)
    if not data.startswith(b"%PDF"):
        raise ValueError("PDF가 아닙니다 (로그인 페이지나 HTML일 수 있음)")
    return data


def collect(sources_csv: Path, out_dir: Path, delay_s: float = 1.0, client: httpx.Client | None = None) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.csv"
    results: list[dict] = []
    own_client = client is None
    client = client or httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT})
    try:
        with sources_csv.open(encoding="utf-8-sig", newline="") as fh:
            rows = [r for r in csv.DictReader(fh) if (r.get("url") or "").strip() and not r["url"].startswith("#")]
        for i, row in enumerate(rows):
            url = row["url"].strip()
            record = {"url": url, "publisher": row.get("publisher", ""), "title": row.get("title", ""),
                      "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            try:
                data = download(client, url)
                name = f"{safe_name(row.get('publisher', ''))}_{safe_name(row.get('title', ''))}_{date.today():%Y%m%d}.pdf"
                (out_dir / name).write_bytes(data)
                record.update(status="ok", file=name, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
                print(f"[ok]   {name}")
            except (httpx.HTTPError, ValueError) as exc:
                record.update(status="fail", file="", sha256="", bytes=0, error=str(exc))
                print(f"[fail] {url}: {exc}", file=sys.stderr)
            results.append(record)
            if i < len(rows) - 1:
                time.sleep(delay_s)  # 학교 서버에 부담을 주지 않도록 간격을 둔다
    finally:
        if own_client:
            client.close()

    fields = ["status", "file", "url", "publisher", "title", "retrieved_at", "sha256", "bytes", "error"]
    new_file = not manifest_path.exists()
    with manifest_path.open("a", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        writer.writerows(results)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sources", type=Path, default=ROOT / "data" / "sources.csv")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--delay", type=float, default=1.0)
    args = parser.parse_args()
    if not args.sources.is_file():
        sys.exit(f"{args.sources} 가 없습니다. data/sources.example.csv 를 복사해 주소를 채우세요.")
    results = collect(args.sources, args.out, args.delay)
    ok = sum(r["status"] == "ok" for r in results)
    print(f"\n완료: {ok}/{len(results)}개 저장 → {args.out}")
    print("다음 단계: 내용·개인정보를 확인한 파일만 data/school/ 로 옮긴 뒤 서버를 다시 시작하세요.")


if __name__ == "__main__":
    main()
