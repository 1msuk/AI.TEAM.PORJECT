"""PDF 텍스트 추출과 조각 나누기. 모든 조각은 원래 쪽 번호를 유지한다."""

from __future__ import annotations

import io
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .text import normalize, split_sentences


class PdfError(ValueError):
    """사용자에게 그대로 보여 줄 수 있는 PDF 처리 오류."""


@dataclass(frozen=True)
class Page:
    number: int  # 1부터 시작
    text: str


@dataclass(frozen=True)
class Chunk:
    page: int
    index: int  # 문서 안에서의 순서
    text: str


MIN_TEXT_CHARS = 30  # 이보다 짧으면 스캔 PDF로 본다


def extract_pages(data: bytes, max_pages: int) -> list[Page]:
    if not data.startswith(b"%PDF"):
        raise PdfError("PDF 파일만 올릴 수 있습니다.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise PdfError("암호가 걸린 PDF는 지원하지 않습니다.")
        if len(reader.pages) > max_pages:
            raise PdfError(f"PDF는 {max_pages}쪽 이하만 올릴 수 있습니다. (현재 {len(reader.pages)}쪽)")
        pages = [Page(i + 1, normalize(p.extract_text() or "")) for i, p in enumerate(reader.pages)]
    except PdfError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        raise PdfError("PDF를 읽을 수 없습니다. 파일이 손상되었는지 확인해 주세요.") from exc

    if sum(len(p.text) for p in pages) < MIN_TEXT_CHARS:
        raise PdfError("글자를 추출할 수 없는 PDF입니다. 스캔 이미지 PDF는 지원하지 않습니다.")
    return pages


def chunk_pages(pages: list[Page], max_chars: int = 400) -> list[Chunk]:
    """쪽 경계를 넘지 않게 문장 단위로 묶는다. 근거 쪽 번호가 정확해야 하기 때문이다."""
    chunks: list[Chunk] = []
    for page in pages:
        buffer = ""
        for sentence in split_sentences(page.text):
            if buffer and len(buffer) + len(sentence) + 1 > max_chars:
                chunks.append(Chunk(page.number, len(chunks), buffer))
                buffer = ""
            # 줄 단위로 이어 붙여 제목·표의 행 경계를 보존한다 (답변 문장 선택에 쓰임)
            buffer = f"{buffer}\n{sentence}" if buffer else sentence
        if buffer:
            chunks.append(Chunk(page.number, len(chunks), buffer))
    return chunks
