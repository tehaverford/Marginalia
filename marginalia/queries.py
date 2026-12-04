"""Named, deterministic graph traversals."""
from __future__ import annotations
from dataclasses import dataclass, field
from collections import deque
import re
from typing import Any, Iterable
import networkx as nx
from rapidfuzz import process, fuzz
from .vault import Note

@dataclass(slots=True)
class QueryResult:
    nodes: list[str] = field(default_factory=list)
    edges: list[tuple[str, str, dict[str, Any]]] = field(default_factory=list)
    summary: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

class GraphQueries:
    def __init__(self, graph: nx.MultiDiGraph, notes: dict[str, Note]):
        self.graph, self.notes = graph, notes

    def _edges(self, node: str, edge_types: set[str] | None = None) -> list[tuple[str,str,dict[str,Any]]]:
        found = []
        for _, target, data in self.graph.out_edges(node, data=True):
            if edge_types is None or data.get("type") in edge_types:
                found.append((node, target, dict(data)))
        for source, _, data in self.graph.in_edges(node, data=True):
            if edge_types is None or data.get("type") in edge_types:
                found.append((node, source, {**dict(data), "direction": "incoming"}))
        # A bidirectional tag-cluster edge can be encountered only once per neighbor.
        unique = {}
        for edge in found: unique[(edge[1], edge[2].get("type"))] = edge
        return list(unique.values())

    def neighbors(self, title: str, hops: int = 1, edge_types: Iterable[str] | None = None) -> QueryResult:
        if title not in self.notes: return QueryResult(summary=f"I couldn't find a note named '{title}'.")
        allowed = set(edge_types) if edge_types else None
        seen, frontier, edges = {title}, {title}, []
        for _ in range(max(0, hops)):
            nxt = set()
            for node in sorted(frontier):
                for edge in self._edges(node, allowed):
                    edges.append(edge)
                    if edge[1] not in seen: nxt.add(edge[1])
            seen |= nxt; frontier = nxt
        nodes = sorted(seen - {title})
        return QueryResult(nodes, edges, f"Found {len(nodes)} notes within {hops} hop(s) of {title}.", {"center": title, "outgoing": sorted(self.notes[title].outgoing), "incoming": sorted(self.notes[title].incoming), "tags": sorted(self.notes[title].tags)})

    def cluster_by_tag(self, tags: Iterable[str], min_overlap: int = 1) -> QueryResult:
        wanted = {t.lower().lstrip("#") for t in tags}
        matched = [n for n, note in self.notes.items() if len(note.tags & wanted) >= min_overlap]
        matched.sort(key=lambda n: (-len(self.notes[n].tags & wanted), n))
        edges = [(a,b,d) for a in matched for b,d in self.graph[a].items() if b in matched for d in d.values() if d.get("type")=="wikilink"]
        return QueryResult(matched, edges, f"{len(matched)} notes match {', '.join('#'+t for t in sorted(wanted))}.", {"tags": sorted(wanted), "overlap": {n: sorted(self.notes[n].tags & wanted) for n in matched}})

    def opposing_tags(self, tag_a: str, tag_b: str) -> QueryResult:
        a, b = tag_a.lower().lstrip("#"), tag_b.lower().lstrip("#")
        left = {n for n,x in self.notes.items() if a in x.tags}; right = {n for n,x in self.notes.items() if b in x.tags}
        shared = sorted(left & right)
        # Shared backlinks are explicit graph structures that touch both clusters.
        bridges = sorted(src for src,note in self.notes.items() if (note.outgoing & left) and (note.outgoing & right))
        return QueryResult(sorted(left | right), [], f"#{a}: {len(left)} notes; #{b}: {len(right)} notes.", {"tag_a":a,"tag_b":b,"count_a":len(left),"count_b":len(right),"shared":shared,"bridging":bridges,"opposing": [f"{x} ↔ {y}" for x in sorted(left) for y in sorted(right) if y in self.notes[x].outgoing or x in self.notes[y].outgoing]})

    def bridge_notes(self, tag_a: str, tag_b: str, max_distance: int = 3) -> QueryResult:
        a, b = tag_a.lower().lstrip("#"), tag_b.lower().lstrip("#")
        left = {n for n,x in self.notes.items() if a in x.tags}; right = {n for n,x in self.notes.items() if b in x.tags}
        # Prefer explicit note-to-note links: tag-cluster edges are useful for
        # expansion, but can collapse a meaningful bridge into a one-edge hop.
        undirected = nx.Graph()
        undirected.add_nodes_from(self.notes)
        for u,v,data in self.graph.edges(data=True):
            if data.get("type") == "wikilink": undirected.add_edge(u,v)
        paths: list[list[str]] = []
        for source in sorted(left):
            for target in sorted(right):
                if source == target: continue
                try:
                    for path in nx.all_simple_paths(undirected, source, target, cutoff=max_distance):
                        paths.append(path)
                except (nx.NetworkXNoPath, nx.NodeNotFound): pass
        # If no explicit-link route exists, allow shared-tag relationships.
        if not paths:
            for u,v,data in self.graph.edges(data=True):
                if data.get("type") == "tag-cluster": undirected.add_edge(u,v)
            for source in sorted(left):
                for target in sorted(right):
                    if source == target: continue
                    try:
                        path = nx.shortest_path(undirected, source, target)
                        if len(path)-1 <= max_distance: paths.append(path)
                    except nx.NetworkXNoPath: pass
        paths.sort(key=lambda p:(len(p), p))
        unique = []
        for p in paths:
            if p not in unique: unique.append(p)
        nodes = list(dict.fromkeys(n for p in unique for n in p))
        edges = [(p[i],p[i+1],{"type":"path"}) for p in unique for i in range(len(p)-1)]
        return QueryResult(nodes, edges, f"Found {len(unique)} bridge path(s) between #{a} and #{b} (up to {max_distance} hops).", {"tag_a":a,"tag_b":b,"bridges":unique,"bridging_notes":sorted(set(nodes)-left-right)})

    def concept_expansion(self, title: str, max_nodes: int = 20) -> QueryResult:
        result = self.neighbors(title, hops=1)
        ranked = sorted(result.nodes, key=lambda n:(-len(self.notes[n].tags & self.notes[title].tags), n))[:max_nodes]
        edges = [e for e in result.edges if e[1] in ranked]
        return QueryResult(ranked, edges, f"Expanded '{title}' to {len(ranked)} adjacent notes.", {**result.metadata,"center":title})

    def search_notes(self, query: str, limit: int = 10) -> QueryResult:
        q = query.strip()
        if not q: return QueryResult(summary="Enter a search term.")
        scored = []
        for title,note in self.notes.items():
            haystack = f"{title} {note.content} {' '.join(note.tags)}"
            score = max(fuzz.WRatio(q,title), fuzz.partial_ratio(q,haystack)*0.85)
            if q.lower() in title.lower() or q.lower() in note.content.lower(): score = max(score, 100)
            if score >= 35: scored.append((score,title))
        scored.sort(key=lambda x:(-x[0],x[1])); nodes=[n for _,n in scored[:limit]]
        return QueryResult(nodes, [], f"Found {len(nodes)} matching notes for '{q}'.", {"search_term":q,"scores":{n:round(s,1) for s,n in scored[:limit]}})
