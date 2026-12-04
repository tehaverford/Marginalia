"""Marginalia command line entry point."""
from pathlib import Path
import typer
import networkx as nx
from rich.console import Console
from rich.markdown import Markdown
from .engine import MarginaliaEngine
from .cli import run_cli

app=typer.Typer(no_args_is_help=True,help="A deterministic thinking partner for your Obsidian vault.")
console=Console()

@app.command()
def cli(vault: Path, config: Path | None=typer.Option(None,"--config","-c",help="Config directory or templates.yaml")) -> None:
    """Start the interactive Rich CLI."""
    run_cli(vault,config)

@app.command()
def tui(vault: Path, config: Path | None=typer.Option(None,"--config","-c")) -> None:
    """Start the three-pane Textual interface."""
    from .tui import run_tui
    run_tui(vault,config)

@app.command()
def query(vault: Path, prompt: str, config: Path | None=typer.Option(None,"--config","-c")) -> None:
    """Run one natural-language query and exit."""
    engine=MarginaliaEngine(vault,config); console.print(Markdown(engine.chat(prompt)))

@app.command()
def index(vault: Path, output: Path=typer.Option(Path("graph.graphml"),"--output","-o")) -> None:
    """Index the vault and export a portable GraphML graph."""
    engine=MarginaliaEngine(vault)
    graph=nx.MultiDiGraph()
    for title,note in engine.notes.items(): graph.add_node(title,path=str(note.path),tags=", ".join(sorted(note.tags)),excerpt=note.excerpt)
    for u,v,data in engine.graph.edges(data=True): graph.add_edge(u,v,**{k:(", ".join(v) if isinstance(v,list) else str(v)) for k,v in data.items()})
    output.parent.mkdir(parents=True,exist_ok=True); nx.write_graphml(graph,output)
    console.print(f"Exported {graph.number_of_nodes()} notes and {graph.number_of_edges()} edges to {output}")

if __name__=="__main__": app()
