"""Helpers for parsing markdown job tables."""
import html
import re


def split_row(line: str) -> list[str]:
    """Split a markdown table row on unescaped pipes."""
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|") and not inner.endswith("\\|"):
        inner = inner[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", inner)]


def parse_link(cell: str) -> tuple[str, str | None]:
    """'**[Text](url)**' -> (Text, url). Plain text -> (text, None)."""
    s = cell.strip().strip("*").strip()
    if s.startswith("[") and "](" in s and s.endswith(")"):
        split = s.rindex("](")
        return html.unescape(s[1:split]).strip(), s[split + 2:-1].strip()
    return html.unescape(s).strip(), None


def is_separator(cells: list[str]) -> bool:
    return all(set(c) <= set("-: ") for c in cells)


def table_rows(lines: list[str], start: int) -> list[list[str]]:
    """Cells of the table whose header is lines[start], up to its end."""
    rows = []
    for line in lines[start + 1:]:
        if not line.strip().startswith("|"):
            break
        cells = split_row(line)
        if not is_separator(cells):
            rows.append(cells)
    return rows
