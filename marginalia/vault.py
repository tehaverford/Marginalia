"""Obsidian Markdown parsing and graph construction."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any

try:
    import frontmatter
except ImportError:  # Allows core parsing in constrained environments; declared dependency is preferred.
    frontmatter = None  # type: ignore[assignment]
import yaml
import networkx as nx
from rapidfuzz import process, fuzz

WIKILINK_RE = re.compile(r"!?\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
INLINE_TAG_RE = re.compile(r"(?<![\w/])#([\w][\w/-]*)")


@dataclass(slots=True)
class Note:
    path: Path
    title: str
    content: str
    frontmatter: dict[str, Any] = field(default_factory=dict)
    tags: set[str] = field(default_factory=set)
    wikilinks: set[str] = field(default_factory=set)
    outgoing: set[str] = field(default_factory=set)
    incoming: set[str] = field(default_factory=set)

    @property
    def excerpt(self) -> str:
        text = re.sub(r"\s+", " ", self.content).strip()
        return text[:200] + ("…" if len(text) > 200 else "")


def _normalize_tag(tag: str) -> str:
    return str(tag).strip().lstrip("#").strip("/").lower()


class VaultParser:
    """Parse Markdown notes and resolve wikilinks in two passes."""
    def __init__(self, vault_path: str | Path, fuzzy_threshold: int = 85):
        self.vault_path = Path(vault_path).expanduser().resolve()
        self.fuzzy_threshold = fuzzy_threshold

    def parse(self) -> dict[str, Note]:
        if not self.vault_path.is_dir():
            raise FileNotFoundError(f"Vault directory does not exist: {self.vault_path}")
        notes: dict[str, Note] = {}
        paths = sorted(p for p in self.vault_path.rglob("*.md") if p.is_file() and ".obsidian" not in p.parts)
        for path in paths:
            if frontmatter is not None:
                post = frontmatter.load(str(path))
                metadata, body = dict(post.metadata), post.content
            else:
                raw = path.read_text(encoding="utf-8")
                match = re.match(r"\A---\s*\n(.*?)\n---\s*\n(.*)\Z", raw, re.S)
                metadata = yaml.safe_load(match.group(1)) or {} if match else {}
                body = match.group(2) if match else raw
            title = path.stem
            raw_tags = metadata.get("tags", [])
            if isinstance(raw_tags, str):
                raw_tags = [raw_tags]
            tags = {_normalize_tag(t) for t in raw_tags if str(t).strip()}
            tags.update(_normalize_tag(t) for t in INLINE_TAG_RE.findall(body))
            tags.discard("")
            links = {link.strip() for link in WIKILINK_RE.findall(body) if link.strip()}
            # A duplicate basename is disambiguated by its relative path.
            key = title if title not in notes else path.relative_to(self.vault_path).with_suffix("").as_posix()
            notes[key] = Note(path, key, body, metadata, tags, links)
        self._resolve_links(notes)
        return notes

    def _resolve_links(self, notes: dict[str, Note]) -> None:
        titles = list(notes)
        by_basename: dict[str, list[str]] = {}
        for title, note in notes.items():
            by_basename.setdefault(Path(title).name.lower(), []).append(title)
            by_basename.setdefault(note.path.stem.lower(), []).append(title)
        for note in notes.values():
            for raw in note.wikilinks:
                target = raw.replace("\\", "/").strip()
                resolved: str | None = target if target in notes else None
                if resolved is None:
                    candidates = by_basename.get(Path(target).name.lower(), [])
                    if len(candidates) == 1:
                        resolved = candidates[0]
                if resolved is None and titles:
                    match = process.extractOne(target, titles, scorer=fuzz.WRatio)
                    if match and match[1] >= self.fuzzy_threshold:
                        resolved = match[0]
                if resolved and resolved != note.title:
                    note.outgoing.add(resolved)
        for note in notes.values():
            for target in note.outgoing:
                notes[target].incoming.add(note.title)


class GraphBuilder:
    """Build a MultiDiGraph; tag-cluster edges are stored in both directions."""
    def __init__(self, notes: dict[str, Note]):
        self.notes = notes

    def build(self) -> nx.MultiDiGraph:
        graph = nx.MultiDiGraph()
        for title, note in self.notes.items():
            graph.add_node(title, note=note, tags=sorted(note.tags), path=str(note.path))
        for title, note in self.notes.items():
            for target in note.outgoing:
                graph.add_edge(title, target, type="wikilink", weight=1.0)
        titles = list(self.notes)
        for i, left in enumerate(titles):
            for right in titles[i + 1:]:
                shared = self.notes[left].tags & self.notes[right].tags
                if shared:
                    weight = float(len(shared))
                    attrs = {"type": "tag-cluster", "weight": weight, "shared_tags": sorted(shared)}
                    graph.add_edge(left, right, **attrs)
                    graph.add_edge(right, left, **attrs)
        return graph
