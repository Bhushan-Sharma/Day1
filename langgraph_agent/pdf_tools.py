"""PDF Q&A tools over a folder of PDFs (default: the parent `stack/` folder and its subfolders).

The PDFs are small, so this uses a simple in-memory keyword index instead of a
vector database. The model searches, then reads the matching pages in full.
"""

from __future__ import annotations

import logging
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from llm import tool_spec

logging.getLogger("pypdf").setLevel(logging.ERROR)  # silence "wrong pointing object" noise

PDF_DIR = Path(os.environ.get("PDF_DIR", Path(__file__).resolve().parent.parent)).resolve()
CHUNK_CHARS = 1200
MAX_READ_CHARS = 15000

_STOPWORDS = set(
    "a an and are as at be by for from has have how i in is it its of on or that the this to was "
    "what when where which who why will with do does can my me you your kya hai ka ki ke".split()
)


@dataclass
class Chunk:
    doc: str
    page: int  # 1-based
    text: str
    terms: Counter


_pages: dict[str, list[str]] = {}  # doc name -> page texts
_chunks: list[Chunk] = []
_loaded_mtimes: dict[str, float] = {}


def _terms(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOPWORDS and len(w) > 1]


_SKIP_DIRS = {".venv", "venv", "node_modules", "__pycache__", ".git"}


def _find_pdfs() -> dict[str, Path]:
    """All PDFs under PDF_DIR, including subfolders, keyed by path relative to PDF_DIR."""
    found = {}
    for p in PDF_DIR.rglob("*.pdf"):
        rel = p.relative_to(PDF_DIR)
        if any(part in _SKIP_DIRS or part.startswith(".") for part in rel.parts[:-1]):
            continue
        found[rel.as_posix()] = p
    return found


def _refresh_index() -> None:
    """(Re)load PDFs that are new or changed since the last call."""
    current = _find_pdfs()
    for name in list(_pages):
        if name not in current:
            _pages.pop(name)
            _loaded_mtimes.pop(name, None)
    for name, path in current.items():
        mtime = path.stat().st_mtime
        if _loaded_mtimes.get(name) == mtime:
            continue
        try:
            reader = PdfReader(path)
            _pages[name] = [(pg.extract_text() or "") for pg in reader.pages]
        except Exception as exc:
            _pages[name] = [f"[Could not read this PDF: {exc}]"]
        _loaded_mtimes[name] = mtime
    _chunks.clear()
    for name, pages in _pages.items():
        for page_no, text in enumerate(pages, start=1):
            for start in range(0, max(len(text), 1), CHUNK_CHARS):
                piece = text[start:start + CHUNK_CHARS + 200]  # small overlap
                if piece.strip():
                    _chunks.append(Chunk(name, page_no, piece, Counter(_terms(piece))))


def _resolve_doc(document: str) -> str:
    _refresh_index()
    if document in _pages:
        return document
    matches = [n for n in _pages if document.lower() in n.lower()]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ValueError(f"No PDF matches '{document}'. Use list_documents to see the names.")
    raise ValueError(f"'{document}' matches several PDFs: {matches}. Be more specific.")


def list_documents() -> str:
    _refresh_index()
    if not _pages:
        return f"No PDFs found in {PDF_DIR}"
    return "\n".join(f"- {name} ({len(pages)} pages)" for name, pages in sorted(_pages.items()))


def search_documents(query: str, max_results: int = 5) -> str:
    _refresh_index()
    q_terms = set(_terms(query))
    if not q_terms:
        return "Query has no searchable words; try more specific keywords."
    scored = []
    for chunk in _chunks:
        hits = {t: chunk.terms[t] for t in q_terms if t in chunk.terms}
        if hits:
            # Reward covering many distinct query words over repeating one word.
            scored.append((len(hits) * 10 + sum(hits.values()), chunk))
    if not scored:
        return "No matches. Try different keywords or synonyms."
    scored.sort(key=lambda s: s[0], reverse=True)
    out = []
    for _, c in scored[: max(1, min(int(max_results), 10))]:
        snippet = re.sub(r"\s+", " ", c.text).strip()
        out.append(f"[{c.doc} | page {c.page}]\n{snippet}")
    return "\n\n---\n\n".join(out)


def read_pages(document: str, start_page: int, end_page: int | None = None) -> str:
    name = _resolve_doc(document)
    pages = _pages[name]
    start = max(1, int(start_page))
    end = min(len(pages), int(end_page or start))
    if start > len(pages):
        raise ValueError(f"{name} has only {len(pages)} pages")
    text = "\n\n".join(f"[{name} | page {i}]\n{pages[i - 1]}" for i in range(start, end + 1))
    if len(text) > MAX_READ_CHARS:
        text = text[:MAX_READ_CHARS] + "\n[...truncated; read fewer pages at a time]"
    return text


TOOL_FUNCS = {
    "list_documents": list_documents,
    "search_documents": search_documents,
    "read_pages": read_pages,
}

TOOL_SPECS = [
    tool_spec("list_documents", "List the available PDF documents and their page counts.", {}, []),
    tool_spec(
        "search_documents",
        "Keyword search across all PDFs. Returns matching passages with document name and page number. "
        "Use specific keywords (e.g. 'age limit', 'negative marking', 'application fee').",
        {"query": {"type": "string"},
         "max_results": {"type": "integer", "description": "1-10, default 5"}},
        ["query"],
    ),
    tool_spec(
        "read_pages",
        "Read the full text of a page range from one PDF. Use after search to get complete context.",
        {"document": {"type": "string", "description": "Document name or a unique part of it"},
         "start_page": {"type": "integer"},
         "end_page": {"type": "integer", "description": "Optional; defaults to start_page"}},
        ["document", "start_page"],
    ),
]

SYSTEM_PROMPT = (
    "You answer questions using ONLY the user's PDF documents. Workflow: search_documents with "
    "good keywords (try 2-3 different searches if needed), then read_pages for the relevant pages, "
    "then answer. Always cite sources as (document name, page N). If the documents do not contain "
    "the answer, say so clearly instead of guessing. Use list_documents if the user asks what "
    "documents are available."
)
