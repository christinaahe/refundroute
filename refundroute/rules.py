"""Filesystem RAG over data/rules/: one markdown file per official source, with front matter.

No index and no embeddings: the agent lists, searches, and reads files, the way a person
would browse a folder of printouts.
"""

from __future__ import annotations

import re
from pathlib import Path

from refundroute import DATA_DIR

STOPWORDS = {
    "the", "and", "for", "can", "get", "you", "are", "what", "how", "does", "with", "from",
    "that", "this", "have", "will", "into", "your", "about", "when", "there", "back", "buy",
}


def parse(text: str) -> tuple[dict, str]:
    """Split '---' front matter (key: value lines) from the body."""
    meta: dict[str, str] = {}
    if text.startswith("---"):
        _, front, body = text.split("---", 2)
        for line in front.strip().splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
        return meta, body.lstrip()
    return meta, text


class RuleCorpus:
    def __init__(self, directory: Path = DATA_DIR / "rules", extra_dirs: tuple[Path, ...] = ()):
        # extra_dirs is for eval fixtures (e.g. a planted prompt-injection file), never production.
        self.directories = (directory, *extra_dirs)

    def _files(self) -> dict[str, Path]:
        return {p.name: p for d in self.directories for p in sorted(d.glob("*.md"))}

    def list(self) -> list[dict]:
        out = []
        for name, path in self._files().items():
            meta, _ = parse(path.read_text())
            out.append({"file": name, "title": meta.get("title", name), "jurisdiction": meta.get("jurisdiction", ""), "checked": meta.get("checked", "")})
        return out

    def search(self, query: str, limit: int = 8) -> list[dict]:
        """Lines that share the most query terms with the query, best first."""
        terms = {t for t in re.findall(r"[a-z0-9€$]+", query.lower()) if len(t) >= 3 and t not in STOPWORDS}
        if not terms:
            return []
        hits = []
        for name, path in self._files().items():
            _, body = parse(path.read_text())
            for number, line in enumerate(body.splitlines(), start=1):
                lowered = line.lower()
                score = sum(1 for t in terms if t in lowered)
                if score:
                    hits.append((score, name, number, line.strip()))
        hits.sort(key=lambda h: (-h[0], h[1], h[2]))
        return [{"file": n, "line": i, "text": t} for _, n, i, t in hits[:limit]]

    def read(self, file: str) -> dict | None:
        """The whole file, or None if it isn't in the corpus. Only listed names are readable."""
        path = self._files().get(file)
        if path is None:
            return None
        meta, body = parse(path.read_text())
        return {"file": file, "title": meta.get("title", file), "url": meta.get("url", ""), "checked": meta.get("checked", ""), "text": body}
