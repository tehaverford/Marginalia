"""Rich-powered interactive command-line interface."""
from __future__ import annotations
from pathlib import Path
import shlex
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from .engine import MarginaliaEngine

console=Console()

def _command(engine: MarginaliaEngine,line: str) -> tuple[str,bool]:
    parts=shlex.split(line); cmd=parts[0].lower() if parts else ""
    if cmd in {"/quit","/exit"}: return "Goodbye.",True
    if cmd=="/help": return engine.chat("help"),False
    if cmd=="/reload": return f"Re-indexed {engine.reload_vault()} notes.",False
    if cmd=="/stats":
        tags={t for n in engine.notes.values() for t in n.tags}
        return f"**Vault statistics**\n\n- Notes: {len(engine.notes)}\n- Tags: {len(tags)}\n- Wikilinks: {sum(len(n.outgoing) for n in engine.notes.values())}\n- Graph nodes: {engine.graph.number_of_nodes()}\n- Graph edges: {engine.graph.number_of_edges()}",False
    if cmd in {"/open","/graph"}:
        title=" ".join(parts[1:])
        if not title: return f"Usage: {cmd} TITLE",False
        if cmd=="/open":
            match=engine._resolve_title(title)
            if not match: return f"No exact/fuzzy note match for '{title}'.",False
            note=engine.notes[match]
            return f"# {match}\n\n{note.content}\n\n**Tags:** {', '.join(sorted(note.tags)) or 'none'}",False
        return engine.chat(f"graph {title}"),False
    if cmd=="/tag": return engine.chat("tag #"+" ".join(parts[1:])),False
    if cmd=="/bridge":
        if len(parts)<3: return "Usage: /bridge TAG_A TAG_B",False
        return engine.chat(f"bridge #{parts[1].lstrip('#')} #{parts[2].lstrip('#')}"),False
    return engine.chat(line),False

def run_cli(vault_path: str | Path,config_path: str | Path | None = None) -> None:
    engine=MarginaliaEngine(vault_path,config_path)
    console.print(Panel.fit(f"[bold]Marginalia[/bold] · {len(engine.notes)} notes indexed\nLocal-first, deterministic, template-driven",border_style="cyan"))
    while True:
        try: line=console.input("[bold cyan]you › [/bold cyan]").strip()
        except (EOFError,KeyboardInterrupt): console.print("\nGoodbye."); break
        if not line: continue
        response,quit_requested=_command(engine,line)
        if response: console.print(Panel(Markdown(response),title="marginalia",border_style="green"))
        if quit_requested: break
