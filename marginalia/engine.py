"""Application orchestration."""
from __future__ import annotations
from pathlib import Path
import networkx as nx
from .vault import VaultParser, GraphBuilder, Note
from .queries import GraphQueries, QueryResult
from .intents import IntentClassifier, TemplateEngine, Intent, IntentType

class MarginaliaEngine:
    def __init__(self,vault_path: str | Path,config_path: str | Path | None = None):
        self.vault_path=Path(vault_path).expanduser().resolve(); self.config_path=config_path
        self.notes: dict[str,Note]={}; self.graph=nx.MultiDiGraph(); self.queries: GraphQueries
        self.classifier: IntentClassifier; self.templates=TemplateEngine(config_path)
        self.reload_vault()

    def reload_vault(self) -> int:
        notes=VaultParser(self.vault_path).parse(); graph=GraphBuilder(notes).build()
        # Swap the complete index only after parsing and graph construction succeed.
        self.notes,self.graph=notes,graph
        self.queries=GraphQueries(graph,notes); self.classifier=IntentClassifier(notes)
        if self.config_path:
            candidate=Path(self.config_path).expanduser()
            if candidate.is_dir(): candidate=candidate / "templates.yaml"
            if candidate.exists(): self.templates.load(candidate)
        return len(notes)

    def chat(self,user_input: str) -> str:
        intent=self.classifier.classify(user_input)
        result=self._execute_query(intent)
        return self.templates.render(intent,result,self.notes,self.queries)

    def _execute_query(self,intent: Intent) -> QueryResult:
        e=intent.entities; kind=intent.type
        if kind in {IntentType.GREETING,IntentType.HELP}: return QueryResult(summary="")
        if kind==IntentType.CONNECTION_HUNT:
            if e.get("tag_a") and e.get("tag_b"):
                bridged=self.queries.bridge_notes(e["tag_a"],e["tag_b"],max_distance=3)
                bridged.metadata["concept"]=f"#{e['tag_a']} ↔ #{e['tag_b']}"
                return bridged
            term=e.get("concept") or e.get("search_term") or intent.raw_query
            found=self.queries.search_notes(term,limit=10)
            if found.nodes:
                expanded=self.queries.concept_expansion(found.nodes[0])
                return QueryResult(expanded.nodes,expanded.edges,expanded.summary,{**expanded.metadata,"concept":term,"matches":found.nodes})
            return found
        if kind==IntentType.CONTRADICTION_CHECK:
            return self.queries.opposing_tags(e.get("tag_a",""),e.get("tag_b","")) if e.get("tag_a") and e.get("tag_b") else QueryResult(summary="Please provide two tags, e.g. `#optimism` and `#pessimism`.")
        if kind==IntentType.BRIDGE:
            return self.queries.bridge_notes(e.get("tag_a",""),e.get("tag_b","")) if e.get("tag_a") and e.get("tag_b") else QueryResult(summary="Please provide two tags, e.g. `/bridge identity environment`.")
        if kind==IntentType.TAG_EXPLORE:
            tag=e.get("tag_a") or e.get("search_term","").lstrip("#").split()[0] if (e.get("tag_a") or e.get("search_term")) else ""
            return self.queries.cluster_by_tag([tag]) if tag else QueryResult(summary="Specify a tag, e.g. `/tag habit`.")
        if kind==IntentType.SYNTHESIS:
            tag=e.get("tag_a") or e.get("concept","").lstrip("#").split()[0] if (e.get("tag_a") or e.get("concept")) else ""
            return self.queries.cluster_by_tag([tag]) if tag else QueryResult(summary="Specify a concept or tag to synthesize.")
        if kind in {IntentType.OPEN_NOTE,IntentType.ELABORATION,IntentType.GRAPH_EXPLORE}:
            title=e.get("note_title") or e.get("concept","")
            match=self._resolve_title(title)
            if not match: return self.queries.search_notes(title)
            if kind==IntentType.OPEN_NOTE: return QueryResult([match],[],f"Opened {match}.",{"note_title":match})
            if kind==IntentType.GRAPH_EXPLORE: return self.queries.concept_expansion(match)
            return self.queries.neighbors(match,1)
        term=e.get("search_term") or e.get("concept") or user_fallback(intent)
        return self.queries.search_notes(term,limit=10)

    def _resolve_title(self,title: str) -> str | None:
        if title in self.notes: return title
        if not title: return None
        from rapidfuzz import process,fuzz
        match=process.extractOne(title,list(self.notes),scorer=fuzz.WRatio)
        return match[0] if match and match[1]>=85 else None

def user_fallback(intent: Intent) -> str:
    return intent.raw_query.strip()
