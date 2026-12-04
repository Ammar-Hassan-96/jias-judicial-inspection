"""Candidate phase-A Arabic legal chunker (offline, no side effects).

Backward-compatible exports: Chunk, split_pages, chunk_documents, normalize.
New: audit_coverage. Do NOT replace installed JIAS module before integration tests.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

AR_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
PAGE_RE = re.compile(r'^\s*\[صفحة\s+(\d+)\]\s*$')


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    page: int | None
    text: str
    start: int
    end: int
    # start is inclusive, end exclusive; offsets are relative to original page text.


def split_pages(text: str, source: str = 'ملف تجريبي') -> list[tuple[int | None, str]]:
    """Preserve page text byte-for-byte at Python-string level, including whitespace.

    Unlike the original, preserve explicitly labeled empty pages so the audit can
    signal them. Unlabeled material before the first marker gets page=None.
    """
    pages: list[tuple[int | None, str]] = []
    current: list[str] = []
    page: int | None = None
    inside_labeled_page = False
    for line in text.splitlines(keepends=True):
        marker = PAGE_RE.fullmatch(line.strip())
        if marker:
            if current or inside_labeled_page:
                pages.append((page, ''.join(current)))
            current = []
            page = int(marker.group(1))
            inside_labeled_page = True
        else:
            current.append(line)
    if current or inside_labeled_page:
        pages.append((page, ''.join(current)))
    return pages


def _find_end(raw: str, start: int, max_chars: int) -> int:
    cap = min(start + max_chars, len(raw))
    if cap == len(raw):
        return cap
    # Prefer paragraph, line and sentence boundaries, but avoid very short chunks.
    # The precedence is intentional: a paragraph ending at 70% can be better than
    # a whitespace-only boundary at 99% that severs an evidence/defense sentence.
    checks = [
        (re.compile(r'\n[ \t]*\n'), .58),
        (re.compile(r'\n'), .66),
        (re.compile(r'[؛؟.!]\s+'), .70),
        (re.compile(r'\s+'), .82),
    ]
    for pattern, threshold in checks:
        lower = start + int(max_chars * threshold)
        if lower >= cap:
            continue
        matches = list(pattern.finditer(raw, lower, cap))
        if matches:
            return matches[-1].end()
    # A very long unbroken token is unavoidable. Its intact provenance still
    # allows later display/review; the source text must never be rewritten.
    return cap


def _safe_overlap_start(raw: str, previous_start: int, end: int, overlap: int) -> int:
    if overlap == 0:
        return end
    candidate = end - overlap
    if candidate <= previous_start:
        return previous_start + 1
    if 0 < candidate < len(raw) and not raw[candidate - 1].isspace() and not raw[candidate].isspace():
        # Extend overlap slightly to start at a word boundary; no characters
        # are lost and the next chunk still respects max_chars.
        left = candidate
        while left > max(previous_start, candidate - 24) and not raw[left - 1].isspace():
            left -= 1
        if left > previous_start and (left == 0 or raw[left - 1].isspace()):
            candidate = left
    return candidate


def chunk_documents(documents: list[tuple[str, str]], max_chars: int = 1800,
                    overlap: int = 180) -> list[Chunk]:
    """Deterministically split page texts without changing source characters.

    Empty pages are NOT fabricated into chunks; call audit_coverage on the same
    documents to detect and review those pages before claiming completeness.
    """
    if not 450 <= max_chars <= 2800 or not 0 <= overlap < max_chars // 3:
        raise ValueError('حدود التقسيم غير مناسبة')
    output: list[Chunk] = []
    for source, body in documents:
        for page, raw in split_pages(body, source):
            if not raw.strip():
                continue
            start = 0
            while start < len(raw):
                end = _find_end(raw, start, max_chars)
                fragment = raw[start:end]
                if fragment.strip():
                    output.append(Chunk(f'C{len(output)+1:05d}', source, page,
                                        fragment, start, end))
                if end == len(raw):
                    break
                nxt = _safe_overlap_start(raw, start, end, overlap)
                if not start < nxt <= end:
                    raise AssertionError('non_progressing_chunk_split')
                start = nxt
    return output


def audit_coverage(documents: list[tuple[str, str]], chunks: list[Chunk]) -> list[dict]:
    """Report gaps, orphan chunks, unknown pages and empty pages; no I/O.

    Empty results = all labeled, nonempty, unambiguous page text is covered
    exactly by source-backed, offset-correct chunks (overlap is allowed).
    This is *text coverage*, NOT semantic extraction or OCR accuracy.
    """
    issues: list[dict] = []
    expected: dict[tuple[str, int | None], str] = {}
    seen_page_numbers: dict[str, list[int]] = {}
    for source, text in documents:
        for page, raw in split_pages(text, source):
            key = (source, page)
            if key in expected:
                issues.append({'code': 'ambiguous_duplicate_page', 'source': source, 'page': page})
            else:
                expected[key] = raw
            if page is None:
                issues.append({'code': 'missing_page_label', 'source': source, 'page': page})
            else:
                seen_page_numbers.setdefault(source, []).append(page)
            if not raw.strip():
                issues.append({'code': 'empty_or_unreadable_page', 'source': source, 'page': page})
    for source, pages in seen_page_numbers.items():
        nums = sorted(set(pages))
        for first, second in zip(nums, nums[1:]):
            if second > first + 1:
                issues.append({'code': 'missing_page_numbers', 'source': source,
                               'page': first, 'next_page': second})

    grouped: dict[tuple[str, int | None], list[Chunk]] = {}
    chunk_ids: set[str] = set()
    for chunk in chunks:
        if chunk.id in chunk_ids:
            issues.append({'code': 'duplicate_chunk_id', 'source': chunk.source,
                           'page': chunk.page, 'chunk': chunk.id})
        chunk_ids.add(chunk.id)
        grouped.setdefault((chunk.source, chunk.page), []).append(chunk)
    for key in grouped.keys() - expected.keys():
        issues.append({'code': 'orphan_chunk', 'source': key[0], 'page': key[1]})
    for (source, page), raw in expected.items():
        ordered = sorted(grouped.get((source, page), []), key=lambda x: (x.start, x.end))
        if not raw.strip():
            continue
        cursor = 0
        for c in ordered:
            if not 0 <= c.start < c.end <= len(raw) or raw[c.start:c.end] != c.text:
                issues.append({'code': 'offset_or_content_mismatch', 'source': source,
                               'page': page, 'chunk': c.id})
                continue
            if c.start > cursor:
                issues.append({'code': 'uncovered_text_gap', 'source': source,
                               'page': page, 'start': cursor, 'end': c.start})
            cursor = max(cursor, c.end)
        if cursor < len(raw):
            issues.append({'code': 'uncovered_text_gap', 'source': source,
                           'page': page, 'start': cursor, 'end': len(raw)})
    return issues


def normalize(s: str) -> str:
    # Retain exact legacy normalization to avoid changing downstream validation.
    return re.sub(r'\s+', ' ', s.translate(AR_DIGITS).strip().replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا'))
