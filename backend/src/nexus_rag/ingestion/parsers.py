"""File parsers. Each returns located segments; normalization happens afterwards."""

import csv
import io
from collections.abc import Callable
from typing import Any

import docx
from bs4 import BeautifulSoup, Tag
from bs4.element import Comment, NavigableString
from docx.table import Table
from docx.text.paragraph import Paragraph
from markdown_it import MarkdownIt
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from nexus_rag.config import Settings
from nexus_rag.errors import DocumentParseError
from nexus_rag.ingestion.normalize import normalize_text
from nexus_rag.ingestion.types import ParsedDocument, Segment

Parser = Callable[[bytes, Settings], ParsedDocument]


class _Headings:
    """Tracks the current heading path, for example ``Guide > Setup > Windows``."""

    def __init__(self) -> None:
        self._stack: list[tuple[int, str]] = []

    def enter(self, level: int, title: str) -> None:
        while self._stack and self._stack[-1][0] >= level:
            self._stack.pop()
        title = " ".join(title.split())
        if title:
            self._stack.append((level, title[:200]))

    @property
    def path(self) -> str | None:
        return " > ".join(title for _, title in self._stack) or None


def decode_text(data: bytes) -> str:
    """Decode by byte order mark, then UTF-8, then Windows-1252, which cannot fail."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def parse_txt(data: bytes, settings: Settings) -> ParsedDocument:
    return ParsedDocument([Segment(decode_text(data))])


def parse_pdf(data: bytes, settings: Settings) -> ParsedDocument:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentParseError("The PDF is password protected")
        page_count = len(reader.pages)
        if page_count > settings.max_pdf_pages:
            raise DocumentParseError(f"The PDF has more than {settings.max_pdf_pages} pages")
        segments = [
            Segment(page.extract_text() or "", page=number)
            for number, page in enumerate(reader.pages, start=1)
        ]
        info = reader.metadata
        attributes = {
            key: str(value)
            for key, value in (
                ("title", info.title if info else None),
                ("author", info.author if info else None),
            )
            if value
        }
    except DocumentParseError:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        raise DocumentParseError("The PDF is damaged or uses unsupported features") from exc

    empty = sum(1 for segment in segments if not segment.text.strip())
    if empty == page_count:
        raise DocumentParseError("The PDF contains no extractable text. Scanned pages need OCR")
    if empty:
        attributes["pages_without_text"] = str(empty)
    return ParsedDocument(segments, attributes, page_count=page_count)


def _table_rows(rows: list[list[str]]) -> str:
    """Render a table so each row is understandable without its header row."""
    rows = [[" ".join(cell.split()) for cell in row] for row in rows]
    rows = [row for row in rows if any(row)]
    if len(rows) < 2:
        return "\n".join(" | ".join(row) for row in rows)
    header, *body = rows
    lines = []
    for row in body:
        pairs = [
            f"{header[i]}: {cell}" if i < len(header) and header[i] else cell
            for i, cell in enumerate(row)
            if cell
        ]
        lines.append("; ".join(pairs))
    return "\n".join(lines)


def parse_docx(data: bytes, settings: Settings) -> ParsedDocument:
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:  # python-docx raises many unrelated types on bad input
        raise DocumentParseError("The DOCX file is damaged") from exc

    headings = _Headings()
    segments: list[Segment] = []
    for block in document.iter_inner_content():
        if isinstance(block, Paragraph):
            style = (block.style.name if block.style else "") or ""
            if style == "Title":
                headings.enter(0, block.text)
            elif style.startswith("Heading ") and style[8:].isdigit():
                headings.enter(int(style[8:]), block.text)
            else:
                segments.append(Segment(block.text, section=headings.path))
        elif isinstance(block, Table):
            rows = [[cell.text for cell in row.cells] for row in block.rows]
            segments.append(Segment(_table_rows(rows), section=headings.path))

    properties = document.core_properties
    attributes = {
        key: value
        for key, value in (("title", properties.title), ("author", properties.author))
        if value
    }
    return ParsedDocument(segments, attributes)


_HTML_DROP = ("script", "style", "noscript", "template", "iframe", "object", "svg", "nav", "form")
_HTML_BLOCKS = {
    "p", "li", "pre", "blockquote", "dt", "dd", "figcaption", "div", "section",
    "article", "main", "address", "td", "th", "body",
}  # fmt: skip


def parse_html(data: bytes, settings: Settings) -> ParsedDocument:
    # Bytes let the parser honour a declared charset.
    soup = BeautifulSoup(data, "lxml")
    title = soup.title.get_text(strip=True) if soup.title else ""
    return ParsedDocument(_html_segments(soup), {"title": title} if title else {})


def _is_hidden(tag: Tag) -> bool:
    style = str(tag.get("style") or "").replace(" ", "").lower()
    return (
        tag.has_attr("hidden")
        or str(tag.get("aria-hidden")).lower() == "true"
        or "display:none" in style
        or "visibility:hidden" in style
    )


def _html_segments(soup: BeautifulSoup) -> list[Segment]:
    for tag in soup.find_all(_HTML_DROP):
        tag.decompose()
    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()
    # Text a human reader cannot see should not influence answers either.
    for tag in soup.find_all(_is_hidden):
        if not tag.decomposed:
            tag.decompose()

    headings = _Headings()
    segments: list[Segment] = []
    buffer: list[str] = []

    def flush() -> None:
        text = "".join(buffer).strip()
        buffer.clear()
        if text:
            segments.append(Segment(text, section=headings.path))

    # Explicit stack instead of recursion: hostile HTML can nest thousands of levels deep.
    root = soup.body or soup
    stack: list[Any] = [root]
    closing = object()
    while stack:
        node = stack.pop()
        if node is closing:
            flush()
        elif isinstance(node, NavigableString):
            buffer.append(str(node))
        elif isinstance(node, Tag):
            name = node.name.lower()
            if name in ("h1", "h2", "h3", "h4", "h5", "h6"):
                flush()
                headings.enter(int(name[1]), node.get_text(" "))
            elif name == "table":
                flush()
                rows = [
                    [cell.get_text(" ") for cell in row.find_all(["td", "th"])]
                    for row in node.find_all("tr")
                ]
                if text := _table_rows(rows):
                    segments.append(Segment(text, section=headings.path))
            elif name == "br":
                buffer.append("\n")
            else:
                if name in _HTML_BLOCKS:
                    flush()
                    stack.append(closing)
                stack.extend(reversed(list(node.children)))
    flush()
    return segments


def parse_markdown(data: bytes, settings: Settings) -> ParsedDocument:
    """Split Markdown by heading, keeping the original source of each block.

    Keeping the source (rather than rendering it) preserves code blocks and list markers,
    which language models read well.
    """
    source = decode_text(data).replace("\r\n", "\n")
    attributes: dict[str, Any] = {}
    if source.startswith("---\n") and (end := source.find("\n---\n", 4)) != -1:
        for line in source[4:end].splitlines():
            key, separator, value = line.partition(":")
            if separator and key.strip().lower() in ("title", "author", "date"):
                attributes[key.strip().lower()] = value.strip().strip("\"'")
        source = source[end + 5 :]

    lines = source.split("\n")
    tokens = MarkdownIt("commonmark").enable("table").parse(source)
    headings = _Headings()
    segments: list[Segment] = []
    table: list[list[str]] | None = None
    for index, token in enumerate(tokens):
        if table is not None:
            if token.type == "tr_open":
                table.append([])
            elif token.type == "inline":
                table[-1].append(token.content)
            elif token.type == "table_close":
                segments.append(Segment(_table_rows(table), section=headings.path))
                table = None
            continue
        if token.level != 0 or token.map is None:
            continue
        if token.type == "heading_open":
            title = tokens[index + 1].content
            headings.enter(int(token.tag[1]), title)
            attributes.setdefault("title", title)
        elif token.type == "table_open":
            table = []
        elif token.type == "html_block":
            segments.extend(
                Segment(inner.text, section=inner.section or headings.path)
                for inner in _html_segments(BeautifulSoup(token.content, "lxml"))
            )
        elif token.type != "hr":
            start, stop = token.map
            segments.append(Segment("\n".join(lines[start:stop]), section=headings.path))
    return ParsedDocument(segments, attributes)


def parse_csv(data: bytes, settings: Settings) -> ParsedDocument:
    """One segment per record, written as ``column: value`` pairs."""
    text = decode_text(data)
    try:
        dialect: Any = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text, newline=""), dialect)
    segments: list[Segment] = []
    header: list[str] = []
    try:
        for number, row in enumerate(reader, start=1):
            if number > settings.max_csv_rows:
                raise DocumentParseError(f"The CSV has more than {settings.max_csv_rows} rows")
            if not any(cell.strip() for cell in row):
                continue
            if not header:
                header = [cell.strip() for cell in row]
                continue
            segments.append(Segment(_table_rows([header, row]), row=number))
    except csv.Error as exc:
        raise DocumentParseError("The CSV file is malformed") from exc
    return ParsedDocument(segments, {"columns": header, "rows": len(segments)})


PARSERS: dict[str, Parser] = {
    "pdf": parse_pdf,
    "docx": parse_docx,
    "txt": parse_txt,
    "markdown": parse_markdown,
    "csv": parse_csv,
    "html": parse_html,
}


def parse_document(data: bytes, file_type: str, settings: Settings) -> ParsedDocument:
    """Parse and normalize. Raises DocumentParseError when there is nothing to index."""
    parsed = PARSERS[file_type](data, settings)
    kept: list[Segment] = []
    total = 0
    for segment in parsed.segments:
        segment.text = normalize_text(segment.text, dehyphenate=file_type == "pdf")
        if not segment.text:
            continue
        if segment.section:
            segment.section = normalize_text(segment.section).replace("\n", " ")
        total += len(segment.text)
        if total > settings.max_extracted_chars:
            raise DocumentParseError("The document contains more text than allowed")
        kept.append(segment)
    if not kept:
        raise DocumentParseError("The document contains no text")
    parsed.segments = kept
    return parsed
