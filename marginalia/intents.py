"""Rule-based intent classification and user-authored response templates."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import re
from typing import Any
import yaml
from .queries import QueryResult
from .vault import Note

class IntentType(str, Enum):
    GREETING="greeting"; CONNECTION_HUNT="connection_hunt"; CONTRADICTION_CHECK="contradiction_check"
    ELABORATION="elaboration"; SYNTHESIS="synthesis"; QUOTE_HUNT="quote_hunt"; WHAT_ABOUT="what_about"
    GRAPH_EXPLORE="graph_explore"; OPEN_NOTE="open_note"; TAG_EXPLORE="tag_explore"; BRIDGE="bridge"; HELP="help"

@dataclass(slots=True)
class Intent:
    type: IntentType
    confidence: float
    entities: dict[str,str] = field(default_factory=dict)
    raw_query: str = ""

DEFAULT_PATTERNS: dict[IntentType,list[str]] = {
 IntentType.GREETING:[r"^(hi|hello|hey|good morning|good evening|start)\b"],
 IntentType.CONNECTION_HUNT:[r"\b(connect\w*|connection|relate|relationship)\b"],
 IntentType.CONTRADICTION_CHECK:[r"\b(contradict\w*|oppos(e|ing)|tension|vs\.?|versus)\b"],
 IntentType.ELABORATION:[r"\b(elaborate|expand|explain|tell me more)\b"],
 IntentType.SYNTHESIS:[r"\b(synthesi[sz]e|combine|integrate|overview)\b"],
 IntentType.QUOTE_HUNT:[r"\b(quote|passage|excerpt|find quotes?)\b"],
 IntentType.WHAT_ABOUT:[r"\b(what|how) about\b"],
 IntentType.GRAPH_EXPLORE:[r"\b(graph|map|visuali[sz]e|structure)\b"],
 IntentType.OPEN_NOTE:[r"\b(open|read|show note)\b"],
 IntentType.TAG_EXPLORE:[r"\b(tag\w*|cluster|group by)\b"],
 IntentType.BRIDGE:[r"\b(bridge|connect between|link .+ and)\b"],
 IntentType.HELP:[r"^(help|commands|\?)\b"],
}

class IntentClassifier:
    def __init__(self, notes: dict[str,Note] | None = None, custom_rules: dict[IntentType,list[str]] | None = None):
        self.notes = notes or {}
        patterns = {k:list(v) for k,v in DEFAULT_PATTERNS.items()}
        for key, values in (custom_rules or {}).items(): patterns.setdefault(key,[]).extend(values)
        self.patterns = {kind:[re.compile(p,re.I) for p in values] for kind,values in patterns.items()}

    def classify(self, query: str) -> Intent:
        text=query.strip()
        matches=[]
        for kind, regexes in self.patterns.items():
            for regex in regexes:
                match=regex.search(text)
                if match: matches.append((len(match.group())/max(1,len(text)),len(match.group()),kind)); break
        if not matches: return Intent(IntentType.WHAT_ABOUT,0.2,self._extract_entities(text),text)
        score,_,kind=max(matches,key=lambda x:(x[0],x[1],-list(IntentType).index(x[2])))
        return Intent(kind,min(1.0,0.55+score),self._extract_entities(text),text)

    def _extract_entities(self, query: str) -> dict[str,str]:
        entities: dict[str,str]={}
        tags=re.findall(r"#([\w][\w/-]*)",query)
        if tags: entities["tag_a"]=tags[0].lower(); entities["tag_b"]=tags[1].lower() if len(tags)>1 else ""
        # Quoted text is the most reliable title/term boundary.
        quoted=re.findall(r"['\"]([^'\"]+)['\"]",query)
        if quoted:
            entities["note_title"]=quoted[0]; entities["concept"]=quoted[0]; entities["search_term"]=quoted[0]
        else:
            lower=query.lower()
            for title in sorted(self.notes,key=len,reverse=True):
                if title.lower() in lower:
                    entities["note_title"]=title; entities.setdefault("concept",title); entities.setdefault("search_term",title); break
            if "note_title" not in entities:
                cleaned=re.sub(r"#\w[\w/-]*", "", query)
                cleaned=re.sub(r"\b(connect\w*|connection|relate|relationship|bridge|between|contradict\w*|opposing|opposition|tension|vs\.?|versus|elaborate|expand|explain|tell me more|synthesi[sz]e|combine|integrate|overview|quote|passage|excerpt|find|graph|map|visuali[sz]e|structure|open|read|show note|tag\w*|cluster|group by|what about|how about)\b", "", cleaned, flags=re.I)
                cleaned=re.sub(r"\b(what|which|the|and|to|on|of|for|between)\b", "", cleaned, flags=re.I).strip(" ?.,:'\"")
                if cleaned:
                    entities.setdefault("concept",cleaned); entities.setdefault("search_term",cleaned)
        return entities

DEFAULT_TEMPLATES: dict[str,list[dict[str,Any]]] = {
 "greeting":[{"pattern":"Hello. I'm Marginalia: a deterministic companion for exploring your notes. Try `/help` or ask what connects two concepts.","slots":[]}],
 "connection_hunt":[{"pattern":"You're circling **{concept}**. Found **{count}** notes:\n\n{list}\n\nDensest cluster: **{first_note}** — walk its graph?","slots":["concept","count","list","first_note"]}],
 "contradiction_check":[{"pattern":"⚖️ **#{tag_a}** ({count_a}) vs **#{tag_b}** ({count_b})\n\n**Shared / bridging notes:**\n{bridging}\n\n**Direct oppositions:**\n{opposing}","slots":["tag_a","tag_b","count_a","count_b","bridging","opposing"]}],
 "elaboration":[{"pattern":"**{note_title}**\n\n{excerpt}\n\n**Connected notes:**\n{list}\n\nTags: {tags}","slots":["note_title","excerpt","list","tags"]}],
 "synthesis":[{"pattern":"A cluster around **{concept}** contains {count} notes:\n\n{list}\n\nTreat this as a reading path, not a claim that the notes agree.","slots":["concept","count","list"]}],
 "quote_hunt":[{"pattern":"Passages matching **{search_term}**:\n\n{list}","slots":["search_term","list"]}],
 "what_about":[{"pattern":"Notes related to **{search_term}**:\n\n{list}","slots":["search_term","list"]}],
 "graph_explore":[{"pattern":"Graph neighborhood for **{note_title}**:\n\n{list}\n\n{edges}","slots":["note_title","list","edges"]}],
 "open_note":[{"pattern":"{note_title}\n\n{content}","slots":["note_title","content"]}],
 "tag_explore":[{"pattern":"Notes tagged **#{tag_a}** ({count}):\n\n{list}","slots":["tag_a","count","list"]}],
 "bridge":[{"pattern":"Bridge paths from **#{tag_a}** to **#{tag_b}**:\n\n{bridges}\n\nIntermediate notes: {bridging_notes}","slots":["tag_a","tag_b","bridges","bridging_notes"]}],
 "help":[{"pattern":"**Marginalia commands**\n\n- `/help` — show this help\n- `/open TITLE` — display a note\n- `/graph TITLE` — expand its graph neighborhood\n- `/tag TAG` — find notes with a tag\n- `/bridge TAG_A TAG_B` — find paths between tag clusters\n- `/stats` — vault statistics\n- `/reload` — re-index the vault\n- `/quit` — exit\n\nYou can also ask natural-language questions; intent matching is rule-based.","slots":[]}]
}

class TemplateEngine:
    def __init__(self, config_path: str | Path | None = None):
        self.templates={k:[dict(x) for x in v] for k,v in DEFAULT_TEMPLATES.items()}
        self.config_path=Path(config_path).expanduser() if config_path else None
        if self.config_path:
            candidate=self.config_path / "templates.yaml" if self.config_path.is_dir() else self.config_path
            if candidate.exists(): self.load(candidate)

    def load(self,path: str | Path) -> None:
        data=yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        for key,value in data.items():
            if key in self.templates and isinstance(value,list): self.templates[key]=value

    def render(self,intent: Intent,result: QueryResult,notes: dict[str,Note],queries: Any) -> str:
        slots=self._build_slots(intent,result,notes)
        options=self.templates.get(intent.type.value,[])
        if not options: return result.summary or "No template configured for this intent."
        for template in options:
            pattern=str(template.get("pattern",""))
            try: return pattern.format_map(_SafeFormat(slots))
            except (ValueError,KeyError): continue
        return result.summary or "The template could not be rendered; check its slots."

    def _build_slots(self,intent: Intent,result: QueryResult,notes: dict[str,Note]) -> dict[str,str]:
        entities=intent.entities; meta=result.metadata
        def bullets(items: list[str]) -> str:
            return "\n".join(f"- {x}" for x in items) if items else "- No matching notes found."
        nodes=result.nodes
        first=nodes[0] if nodes else "No cluster found"
        slots={k:str(v) for k,v in entities.items()}
        slots.update({"count":str(len(nodes)),"count_a":str(meta.get("count_a",0)),"count_b":str(meta.get("count_b",0)),"list":bullets(nodes),"first_note":first,
          "bridging":bullets(meta.get("bridging",meta.get("shared",[]))),"opposing":bullets(meta.get("opposing",[])),
          "bridges":"\n".join(" → ".join(p) for p in meta.get("bridges",[])) or "- No paths found.",
          "bridging_notes":", ".join(meta.get("bridging_notes",[])) or "none", "tags":", ".join(meta.get("tags",[])) or "none",
          "edges":bullets([f"{u} → {v} ({d.get('type','edge')})" for u,v,d in result.edges]),
          "excerpt":notes[entities.get("note_title",first)].excerpt if entities.get("note_title",first) in notes else "",
          "content":notes[entities.get("note_title",first)].content if entities.get("note_title",first) in notes else "",
          "note_title":entities.get("note_title",first),"concept":entities.get("concept",meta.get("concept",entities.get("search_term","your topic"))),
          "search_term":entities.get("search_term",entities.get("concept","your topic")),"tag_a":entities.get("tag_a",meta.get("tag_a","tag")),"tag_b":entities.get("tag_b",meta.get("tag_b","tag"))})
        return slots

class _SafeFormat(dict):
    def __missing__(self,key: str) -> str: return "{"+key+"}"
