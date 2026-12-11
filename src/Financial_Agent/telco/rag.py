"""NOC knowledge base retrieval (RAG) over SOPs, policies and guides.

Documents are Markdown files in ``data/telco/knowledge``. Each file is split
into chunks at its ``##`` headings (title + section heading are kept with the
chunk), and chunks are ranked with BM25 - a sparse lexical retriever that
needs no model download and runs anywhere. A query that names a document id
(for example ``SOP-PWR-001``) boosts that document.

The agent reaches this through the ``search_noc_knowledge`` tool and must cite
the returned document ids in its answers.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from Financial_Agent.telco.data import DATA_DIR

KNOWLEDGE_DIR = DATA_DIR / "knowledge"

_STOP = set("""a an the and or of to in on for with is are be by as at from that this it its into
than then when if do not no can may must per about over under after before all any each""".split())
_DOC_ID = re.compile(r"\b([A-Z]{2,6}-[A-Z0-9]{2,6}-\d{3}|REF-3GPP-ALARM)\b")


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP and len(t) > 1]


@lru_cache(maxsize=1)
def _index() -> dict:
    chunks = []
    for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        title = lines[0].lstrip("# ").strip() if lines else path.stem
        doc_id = title.split()[0]
        sections, current, buf = [], "Overview", []
        for line in lines[1:]:
            if line.startswith("## "):
                if any(x.strip() for x in buf):
                    sections.append((current, "\n".join(buf).strip()))
                current, buf = line[3:].strip(), []
            else:
                buf.append(line)
        if any(x.strip() for x in buf):
            sections.append((current, "\n".join(buf).strip()))
        for heading, body in sections:
            full = f"{title}\n{heading}\n{body}"
            chunks.append({"doc_id": doc_id, "title": title, "section": heading,
                           "text": body, "file": path.name, "tokens": _tokens(full)})
    n = len(chunks)
    df = Counter()
    for c in chunks:
        df.update(set(c["tokens"]))
    avgdl = sum(len(c["tokens"]) for c in chunks) / max(n, 1)
    idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
    return {"chunks": chunks, "idf": idf, "avgdl": avgdl}


def search(query: str, top_k: int = 4, k1: float = 1.5, b: float = 0.75) -> list[dict]:
    """Return the best matching knowledge chunks for a query."""
    idx = _index()
    q = _tokens(query)
    wanted_ids = set(_DOC_ID.findall(query))
    scored = []
    for c in idx["chunks"]:
        tf = Counter(c["tokens"])
        dl = len(c["tokens"])
        s = 0.0
        for t in q:
            if t not in tf:
                continue
            f = tf[t]
            s += idx["idf"].get(t, 0.0) * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / idx["avgdl"]))
        if c["doc_id"] in wanted_ids:
            s += 5.0
        if s > 0:
            scored.append((s, c))
    scored.sort(key=lambda x: -x[0])
    return [{"doc_id": c["doc_id"], "title": c["title"], "section": c["section"],
             "score": round(s, 2), "text": c["text"]} for s, c in scored[:top_k]]


def list_documents() -> list[dict]:
    seen = {}
    for c in _index()["chunks"]:
        seen.setdefault(c["doc_id"], {"doc_id": c["doc_id"], "title": c["title"], "sections": 0})
        seen[c["doc_id"]]["sections"] += 1
    return list(seen.values())
