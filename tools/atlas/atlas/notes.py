"""Lexical search over the public Atlas notes, standard library only.

Every hit carries its source path, an optional Git revision (None outside a
git checkout) and a section-local status. A default `public` status certifies
nothing. Vectors are not
offered: `VECTORS` records why, so a reader never mistakes absence for a
silent fallback.
"""
import hashlib
import math
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Only public folder documents and cleared worked investigations are indexed.
SOURCES = ("README.md", "REPRODUCE.md", "SOURCES.md", "ai/*.md", "examples/*/README.md")
VECTORS = {"available": False,
           "reason": "optional, not shipped: the embedding service it used needs a GPU host "
                     "that standalone users do not have; lexical search is the supported path"}
STATUS = re.compile(r"<!--\s*status:\s*([a-z_]+)\s*-->")
WORD = re.compile(r"[A-Za-z0-9_]+")


def tokens(text):
    return [w.lower() for w in WORD.findall(text)]


def revision(path):
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%h", "--", str(path)], cwd=path.parent,
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def sections(text):
    """Split at headings. A `<!-- status: x -->` line sets the status of its section."""
    heading, lines = "", []
    for line in text.splitlines():
        if line.startswith("#"):
            if lines or heading:
                yield heading, lines
            heading, lines = line.lstrip("#").strip(), []
        else:
            lines.append(line)
    yield heading, lines


def build(root=ROOT):
    docs = []
    for pattern in SOURCES:
        for path in sorted(Path(root).glob(pattern)):
            raw = path.read_bytes()
            rel = path.relative_to(root).as_posix()
            base = dict(path=rel, sha256=hashlib.sha256(raw).hexdigest()[:16], revision=revision(path))
            for heading, lines in sections(raw.decode("utf-8")):
                body = "\n".join(lines)
                marks = STATUS.findall(body)
                text = STATUS.sub("", body).strip()
                if text:
                    docs.append(dict(base, heading=heading, status=marks[-1] if marks else "public",
                                     text=text, terms=tokens(heading + " " + text)))
    return docs


def search(docs, query, limit=5):
    """Okapi BM25 over the sections. Ties keep source order."""
    words = tokens(query)
    if not words:
        raise ValueError("query has no searchable words")
    n = len(docs)
    avg = sum(len(d["terms"]) for d in docs) / max(n, 1)
    df = {w: sum(w in d["terms"] for d in docs) for w in set(words)}
    hits = []
    for order, d in enumerate(docs):
        score = 0.0
        for w in words:
            f = d["terms"].count(w)
            if f:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                score += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(d["terms"]) / avg))
        if score:
            hits.append((-score, order, d))
    hits.sort(key=lambda h: (h[0], h[1]))
    return {"query": query, "vectors": VECTORS, "sections": n,
            "hits": [dict(path=d["path"], heading=d["heading"], status=d["status"],
                          revision=d["revision"], sha256=d["sha256"], score=round(-s, 4),
                          excerpt=d["text"][:240]) for s, _, d in hits[:limit]]}
