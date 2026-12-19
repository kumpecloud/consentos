"""Render legal-document Markdown as a safe HTML fragment.

The converter escapes the source first, then applies a small Markdown
subset: headings, paragraphs, lists, tables, block quotes, fenced code,
horizontal rules, emphasis and http(s) or root-relative links. Raw HTML
in the source is shown as text, so a document cannot inject scripts.
"""

from __future__ import annotations

import html
import re

_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
_HR = re.compile(r"^(?:-{3,}|\*{3,}|_{3,})$")
_UL = re.compile(r"^[-*+]\s+(.+)$")
_OL = re.compile(r"^(\d+)\.\s+(.+)$")
_QUOTE = re.compile(r"^>\s?(.*)$")
_FENCE = re.compile(r"^```")
_TABLE_DIVIDER = re.compile(r"^\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?$")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_CODE = re.compile(r"`([^`]+)`")
_BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_ITALIC = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)|(?<!_)_(?!_)(.+?)(?<!_)_(?!_)")
_SAFE_HREF = re.compile(r"^(https?://[^\s]+|/[^\s]*)$", re.IGNORECASE)


def render_markdown(source: str) -> str:
    """Turn Markdown into an HTML fragment safe to embed in a page."""
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        if _FENCE.match(line.strip()):
            html_block, index = _read_fence(lines, index)
            blocks.append(html_block)
            continue
        if _HR.match(line.strip()):
            blocks.append("<hr>")
            index += 1
            continue
        heading = _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            blocks.append(f"<h{level}>{_inline(heading.group(2).strip())}</h{level}>")
            index += 1
            continue
        if _is_table_start(lines, index):
            html_block, index = _read_table(lines, index)
            blocks.append(html_block)
            continue
        if _UL.match(line):
            html_block, index = _read_list(lines, index, ordered=False)
            blocks.append(html_block)
            continue
        if _OL.match(line):
            html_block, index = _read_list(lines, index, ordered=True)
            blocks.append(html_block)
            continue
        if _QUOTE.match(line):
            html_block, index = _read_quote(lines, index)
            blocks.append(html_block)
            continue
        html_block, index = _read_paragraph(lines, index)
        blocks.append(html_block)
    return "\n".join(blocks)


def _read_fence(lines: list[str], start: int) -> tuple[str, int]:
    index = start + 1
    body: list[str] = []
    while index < len(lines) and not _FENCE.match(lines[index].strip()):
        body.append(html.escape(lines[index]))
        index += 1
    if index < len(lines):
        index += 1
    return f"<pre><code>{'\n'.join(body)}</code></pre>", index


def _read_list(lines: list[str], start: int, *, ordered: bool) -> tuple[str, int]:
    pattern = _OL if ordered else _UL
    items: list[str] = []
    index = start
    while index < len(lines):
        match = pattern.match(lines[index])
        if match is None:
            break
        text = match.group(2) if ordered else match.group(1)
        items.append(f"<li>{_inline(text)}</li>")
        index += 1
    tag = "ol" if ordered else "ul"
    return f"<{tag}>{''.join(items)}</{tag}>", index


def _read_quote(lines: list[str], start: int) -> tuple[str, int]:
    parts: list[str] = []
    index = start
    while index < len(lines):
        match = _QUOTE.match(lines[index])
        if match is None:
            break
        parts.append(match.group(1))
        index += 1
    return f"<blockquote><p>{_inline(' '.join(parts).strip())}</p></blockquote>", index


def _read_paragraph(lines: list[str], start: int) -> tuple[str, int]:
    parts = [lines[start].strip()]
    index = start + 1
    while index < len(lines) and lines[index].strip() and not _starts_block(lines, index):
        parts.append(lines[index].strip())
        index += 1
    return f"<p>{_inline(' '.join(parts))}</p>", index


def _is_table_start(lines: list[str], index: int) -> bool:
    return (
        index + 1 < len(lines)
        and "|" in lines[index]
        and _TABLE_DIVIDER.match(lines[index + 1].strip()) is not None
    )


def _read_table(lines: list[str], start: int) -> tuple[str, int]:
    header = _table_cells(lines[start])
    index = start + 2
    rows: list[list[str]] = []
    while index < len(lines) and "|" in lines[index] and lines[index].strip():
        rows.append(_table_cells(lines[index]))
        index += 1
    head = "".join(f"<th>{_inline(cell)}</th>" for cell in header)
    body = "".join(
        "<tr>" + "".join(f"<td>{_inline(cell)}</td>" for cell in row) + "</tr>" for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>", index


def _table_cells(line: str) -> list[str]:
    stripped = line.strip().strip("|")
    return [cell.strip() for cell in stripped.split("|")]


def _starts_block(lines: list[str], index: int) -> bool:
    line = lines[index]
    stripped = line.strip()
    return bool(
        _FENCE.match(stripped)
        or _HR.match(stripped)
        or _HEADING.match(line)
        or _UL.match(line)
        or _OL.match(line)
        or _QUOTE.match(line)
        or _is_table_start(lines, index)
    )


def _inline(text: str) -> str:
    escaped = html.escape(text)
    placeholders: list[str] = []

    def stash(fragment: str) -> str:
        placeholders.append(fragment)
        return f"\x00{len(placeholders) - 1}\x00"

    def replace_code(match: re.Match[str]) -> str:
        return stash(f"<code>{match.group(1)}</code>")

    def replace_link(match: re.Match[str]) -> str:
        label = match.group(1)
        href = html.unescape(match.group(2).strip())
        if not _SAFE_HREF.match(href):
            return label
        safe_href = html.escape(href, quote=True)
        extra = (
            ' target="_blank" rel="noopener noreferrer"' if href.lower().startswith("http") else ""
        )
        return stash(f'<a href="{safe_href}"{extra}>{label}</a>')

    escaped = _CODE.sub(replace_code, escaped)
    escaped = _LINK.sub(replace_link, escaped)
    escaped = _BOLD.sub(lambda m: f"<strong>{m.group(1) or m.group(2)}</strong>", escaped)
    escaped = _ITALIC.sub(lambda m: f"<em>{m.group(1) or m.group(2)}</em>", escaped)
    for index, fragment in enumerate(placeholders):
        escaped = escaped.replace(f"\x00{index}\x00", fragment)
    return escaped
