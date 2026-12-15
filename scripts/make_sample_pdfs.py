"""시연·테스트용 가상 학사 자료 PDF 생성 스크립트.

실제 학교 자료가 정해지기 전까지 개발과 평가에 쓰는 '가상대학교' 문서를 만든다.
LibreOffice(soffice)로 HTML을 PDF로 변환하므로 개발 PC에서만 실행하면 되고,
생성된 PDF는 data/sample_school/ 에 커밋해 두어 테스트와 CI가 그대로 사용한다.

사용법:
    python scripts/make_sample_pdfs.py
"""

from __future__ import annotations

import datetime as dt
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "sample_school"
WEEKDAYS = "월화수목금토일"


def d(year: int, month: int, day: int) -> str:
    """날짜를 '2027. 3. 4.(목)' 형식으로 만든다. 요일은 실제 달력으로 계산한다."""
    date = dt.date(year, month, day)
    return f"{year}. {month}. {day}.({WEEKDAYS[date.weekday()]})"


HEADER = "※ 이 문서는 서비스 시연과 테스트를 위한 가상 자료입니다. 실제 학교의 학사 기준이 아닙니다."

DOCS: dict[str, list[str]] = {
    "2027-1학기_수강신청_안내": [
        f"""<h1>가상대학교 2027학년도 1학기 수강신청 안내</h1><p>{HEADER}</p>
        <h2>1. 수강신청 일정</h2>
        <p>수강신청 기간은 {d(2027, 2, 15)}부터 {d(2027, 2, 18)}까지이며, 매일 10:00부터 17:00까지 학교 포털에서 신청합니다.</p>
        <p>신입생 수강신청은 {d(2027, 2, 22)} 하루 동안 별도로 진행합니다.</p>""",
        """<h2>2. 신청 가능 학점</h2>
        <p>한 학기 최대 신청 학점은 18학점입니다. 직전 학기 평점평균이 3.5 이상인 학생은 21학점까지 신청할 수 있습니다.</p>
        <p>한 학기 최소 신청 학점은 12학점이며, 마지막 학기 학생은 예외로 합니다.</p>""",
        f"""<h2>3. 수강 정정과 철회</h2>
        <p>수강 정정 기간은 {d(2027, 3, 4)}부터 {d(2027, 3, 8)}까지입니다. 정정 기간이 지나면 과목을 추가하거나 변경할 수 없습니다.</p>
        <p>수강 철회 기간은 {d(2027, 3, 22)}부터 {d(2027, 3, 26)}까지이며, 철회한 과목은 성적표에 표시되지 않습니다.</p>
        <p>문의: 학사지원팀 (내선 1234)</p>""",
    ],
    "휴학_복학_안내": [
        f"""<h1>가상대학교 휴학·복학 안내</h1><p>{HEADER}</p>
        <h2>1. 일반휴학</h2>
        <p>일반휴학은 학기 개시일 전까지 학교 포털에서 신청하고 학과장 승인을 받아야 합니다.</p>
        <p>2027학년도 1학기 일반휴학 신청 기간은 {d(2027, 1, 18)}부터 {d(2027, 2, 26)}까지입니다.</p>
        <p>일반휴학은 재학 기간 중 통산 6학기까지 가능합니다.</p>""",
        """<h2>2. 군휴학과 복학</h2>
        <p>군휴학은 입영통지서 사본을 첨부하여 신청하며, 통산 휴학 기간에 포함하지 않습니다.</p>
        <p>복학은 복학 예정 학기 시작 전 복학 신청 기간에 포털에서 신청합니다. 전역 후 복학하는 학생은 전역증 사본을 제출합니다.</p>
        <p>문의: 학사지원팀 (내선 1234)</p>""",
    ],
    "교내장학금_안내": [
        f"""<h1>가상대학교 2027학년도 교내장학금 안내</h1><p>{HEADER}</p>
        <h2>1. 성적우수장학금</h2>
        <p>성적우수장학금은 직전 학기 평점평균 3.0 이상이고 15학점 이상 이수한 재학생에게 지급합니다.</p>
        <p>장학금 신청 기간은 {d(2027, 2, 1)}부터 {d(2027, 2, 10)}까지이며 학교 포털에서 신청합니다.</p>""",
        """<h2>2. 생활지원장학금</h2>
        <p>생활지원장학금은 한국장학재단 소득분위 기준에 따라 선발하며, 성적 기준은 직전 학기 평점평균 2.0 이상입니다.</p>
        <p>장학금은 다른 교내장학금과 중복하여 받을 수 없습니다.</p>
        <p>문의: 학생지원팀 (내선 5678)</p>""",
    ],
    "2027-1학기_학사일정": [
        f"""<h1>가상대학교 2027학년도 1학기 학사일정</h1><p>{HEADER}</p>
        <table border="1" cellpadding="6">
        <tr><th>일정</th><th>기간</th></tr>
        <tr><td>장학금 신청</td><td>{d(2027, 2, 1)} ~ {d(2027, 2, 10)}</td></tr>
        <tr><td>수강신청</td><td>{d(2027, 2, 15)} ~ {d(2027, 2, 18)}</td></tr>
        <tr><td>개강</td><td>{d(2027, 3, 2)}</td></tr>
        <tr><td>수강 정정</td><td>{d(2027, 3, 4)} ~ {d(2027, 3, 8)}</td></tr>
        <tr><td>수강 철회</td><td>{d(2027, 3, 22)} ~ {d(2027, 3, 26)}</td></tr>
        <tr><td>중간고사</td><td>{d(2027, 4, 19)} ~ {d(2027, 4, 23)}</td></tr>
        <tr><td>기말고사</td><td>{d(2027, 6, 14)} ~ {d(2027, 6, 18)}</td></tr>
        </table>""",
    ],
}


def build(out_dir: Path = OUT_DIR) -> list[Path]:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        sys.exit("LibreOffice(soffice)가 필요합니다. 설치 후 다시 실행하세요.")
    out_dir.mkdir(parents=True, exist_ok=True)
    from pypdf import PdfReader, PdfWriter  # 쪽 단위 PDF를 하나로 합칠 때만 필요

    made: list[Path] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for name, pages in DOCS.items():
            # HTML 쪽 나눔은 변환기마다 다르게 처리되므로 쪽마다 PDF를 만든 뒤 합친다.
            writer = PdfWriter()
            for no, body in enumerate(pages, start=1):
                html = (
                    '<html><head><meta charset="utf-8">'
                    '<style>body{font-family:"Noto Sans CJK KR","NanumGothic",sans-serif;font-size:12pt}</style>'
                    f"</head><body>{body}</body></html>"
                )
                src = tmp_path / f"{name}_{no}.html"
                src.write_text(html, encoding="utf-8")
                subprocess.run(
                    [soffice, "--headless", "--convert-to", "pdf:writer_web_pdf_Export",
                     "--outdir", str(tmp_path), str(src)],
                    check=True, capture_output=True, timeout=120,
                )
                for page in PdfReader(tmp_path / f"{name}_{no}.pdf").pages:
                    writer.add_page(page)
            target = out_dir / f"{name}.pdf"
            with target.open("wb") as fh:
                writer.write(fh)
            made.append(target)
    return made


if __name__ == "__main__":
    for path in build():
        print("생성:", path.relative_to(ROOT))
