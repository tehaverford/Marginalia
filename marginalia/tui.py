"""Optional three-pane Textual interface."""
from __future__ import annotations
from pathlib import Path
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Header, Footer, Input, RichLog, Static
from textual.binding import Binding
from rich.markdown import Markdown
from .engine import MarginaliaEngine

class MarginaliaTUI(App[None]):
    CSS="""
    Screen { layout: vertical; }
    #body { height: 1fr; }
    #chat { width: 2fr; border: round $accent; }
    #side { width: 1fr; }
    #graph, #note { height: 1fr; border: round $accent; }
    #prompt { dock: bottom; }
    """
    BINDINGS=[Binding("ctrl+c","focus_chat","Chat"),Binding("ctrl+g","focus_graph","Graph"),Binding("ctrl+n","focus_note","Note"),Binding("ctrl+r","reload_vault","Reload"),Binding("ctrl+l","clear_chat","Clear"),Binding("ctrl+q","quit","Quit")]
    def __init__(self,vault_path: str | Path,config_path: str | Path | None=None):
        super().__init__(); self.engine=MarginaliaEngine(vault_path,config_path); self.last_nodes=[]
    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="body"):
            yield RichLog(id="chat",wrap=True,markup=True)
            with Vertical(id="side"):
                yield Static("Graph neighborhood will appear here.",id="graph")
                yield RichLog(id="note",wrap=True,markup=True)
        yield Input(placeholder="Ask Marginalia or enter /help…",id="prompt")
        yield Footer()
    def on_mount(self) -> None:
        self.query_one("#chat",RichLog).write(Markdown(f"**Marginalia** · {len(self.engine.notes)} notes indexed. Type `/help` for commands."))
        self.query_one("#prompt",Input).focus()
    def on_input_submitted(self,event: Input.Submitted) -> None:
        line=event.value.strip(); event.input.value=""
        if not line: return
        chat=self.query_one("#chat",RichLog); chat.write(Markdown(f"**You:** {line}"))
        try:
            if line.startswith("/reload"):
                response=f"Re-indexed {self.engine.reload_vault()} notes."
            elif line.startswith("/open "):
                title=line[6:].strip(); match=self.engine._resolve_title(title)
                if match:
                    note=self.engine.notes[match]; pane=self.query_one("#note",RichLog); pane.clear(); pane.write(Markdown(f"# {match}\n\n{note.content}")); response=f"Opened **{match}** in the note pane."
                else: response=f"No note found for '{title}'."
            elif line.startswith("/stats"):
                response=f"{len(self.engine.notes)} notes · {self.engine.graph.number_of_edges()} graph edges."
            else: response=self.engine.chat(line)
            chat.write(Markdown(response))
            # Graph pane follows the latest query result by showing note links from intent.
            intent=self.engine.classifier.classify(line); title=intent.entities.get("note_title") or intent.entities.get("concept","")
            match=self.engine._resolve_title(title)
            if match:
                result=self.engine.queries.concept_expansion(match); self.last_nodes=result.nodes
                graph_text=f"**Center:** {match}\n\n"+("\n".join(f"• {n}  ·  {', '.join(sorted(self.engine.notes[n].tags))}" for n in result.nodes) or "No neighbors.")
                self.query_one("#graph",Static).update(graph_text)
        except Exception as exc: chat.write(Markdown(f"**Error:** `{exc}`"))
    def action_focus_chat(self) -> None: self.query_one("#prompt",Input).focus()
    def action_focus_graph(self) -> None: self.query_one("#graph",Static).focus()
    def action_focus_note(self) -> None: self.query_one("#note",RichLog).focus()
    def action_reload_vault(self) -> None:
        count=self.engine.reload_vault(); self.query_one("#chat",RichLog).write(Markdown(f"Re-indexed {count} notes."))
    def action_clear_chat(self) -> None: self.query_one("#chat",RichLog).clear()

def run_tui(vault_path: str | Path,config_path: str | Path | None=None) -> None:
    MarginaliaTUI(vault_path,config_path).run()
