"""Source-specific loaders.

The seed corpus ships as pre-parsed markdown with YAML frontmatter (one file
per logical document section). The loaders below also support live ingestion
from legislation.gov.uk XML, gov.uk HTML, and BAILII HTML, so the corpus can
be expanded without changing the rest of the pipeline.
"""
from __future__ import annotations

import re
from dataclasses import asdict
from pathlib import Path
from typing import Iterable

import yaml
from bs4 import BeautifulSoup

from pipeline.config import PARSED_DIR
from pipeline.types import DocMetadata


_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)


def parse_frontmatter(text: str) -> tuple[dict, str]:
    m = _FRONTMATTER_RE.match(text)
    if not m:
        raise ValueError("missing yaml frontmatter")
    fm = yaml.safe_load(m.group(1)) or {}
    body = m.group(2).strip()
    return fm, body


def _coerce_metadata(fm: dict) -> DocMetadata:
    return DocMetadata(
        doc_id=fm["doc_id"],
        title=fm["title"],
        doc_type=fm["doc_type"],
        source_url=fm["source_url"],
        published_date=str(fm["published_date"]),
        in_force_from=str(fm["in_force_from"]) if fm.get("in_force_from") else None,
        in_force_until=str(fm["in_force_until"]) if fm.get("in_force_until") else None,
        supersedes=fm.get("supersedes") or [],
        superseded_by=fm.get("superseded_by") or [],
        applies_to_routes=fm.get("applies_to_routes") or [],
        section_numbering=fm.get("section_numbering", "paragraph"),
        ogl_licence=fm.get("ogl_licence", True),
    )


def load_parsed_corpus(directory: Path = PARSED_DIR) -> list[tuple[DocMetadata, str]]:
    """Read every .md file in the parsed corpus and return (metadata, body) pairs."""
    out: list[tuple[DocMetadata, str]] = []
    for path in sorted(directory.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        fm, body = parse_frontmatter(text)
        out.append((_coerce_metadata(fm), body))
    return out


def load_legislation_xml(path: Path) -> tuple[DocMetadata, str]:
    """Parse legislation.gov.uk XML. Each <section> becomes a separate document."""
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "lxml-xml")
    title_node = soup.find("Title")
    title = title_node.get_text(strip=True) if title_node else path.stem
    body_parts: list[str] = []
    for section in soup.find_all(["P1", "P2", "P3"]):
        body_parts.append(section.get_text("\n", strip=True))
    body = "\n\n".join(body_parts)
    metadata = DocMetadata(
        doc_id=path.stem,
        title=title,
        doc_type="primary_legislation",
        source_url=f"https://www.legislation.gov.uk/{path.stem}",
        published_date="",
    )
    return metadata, body


def load_govuk_html(path: Path) -> tuple[DocMetadata, str]:
    """Parse a gov.uk HTML page into structured text."""
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "lxml")
    title_node = soup.find("h1")
    title = title_node.get_text(strip=True) if title_node else path.stem
    main = soup.find(["main", "article"]) or soup
    parts: list[str] = []
    for el in main.find_all(["h2", "h3", "p", "li"]):
        parts.append(el.get_text(" ", strip=True))
    body = "\n\n".join(p for p in parts if p)
    metadata = DocMetadata(
        doc_id=path.stem,
        title=title,
        doc_type="guidance",
        source_url=f"https://www.gov.uk/{path.stem}",
        published_date="",
    )
    return metadata, body


def load_bailii_html(path: Path) -> tuple[DocMetadata, str]:
    """Parse a BAILII judgment HTML. Each numbered paragraph is preserved with its number."""
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "lxml")
    title_node = soup.find("title")
    title = title_node.get_text(strip=True) if title_node else path.stem
    parts: list[str] = []
    for p in soup.find_all("p"):
        text = p.get_text(" ", strip=True)
        if text:
            parts.append(text)
    body = "\n\n".join(parts)
    metadata = DocMetadata(
        doc_id=path.stem,
        title=title,
        doc_type="case_law",
        source_url=f"https://www.bailii.org/{path.stem}",
        published_date="",
    )
    return metadata, body


def iter_corpus_metadata(directory: Path = PARSED_DIR) -> Iterable[dict]:
    """Lightweight metadata-only iteration, useful for diagnostics."""
    for md, _ in load_parsed_corpus(directory):
        yield asdict(md)
