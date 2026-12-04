from pathlib import Path
from marginalia.vault import VaultParser, GraphBuilder
from marginalia.queries import GraphQueries
from marginalia.engine import MarginaliaEngine

VAULT=Path(__file__).parents[1]/"test_vault"

def test_parse_links_and_backlinks():
    notes=VaultParser(VAULT).parse()
    a=notes["Atomic Habits - Identity-Based Habits"]
    b=notes["Tiny Habits - Environment Design"]
    assert "identity" in a.tags and "habit" in a.tags
    assert b.title in a.outgoing and a.title in b.incoming

def test_bridge_finds_synthesis_path():
    notes=VaultParser(VAULT).parse(); graph=GraphBuilder(notes).build(); q=GraphQueries(graph,notes)
    result=q.bridge_notes("identity","environment",max_distance=3)
    assert result.metadata["bridges"]
    assert "Habit Formation Synthesis" in result.nodes

def test_engine_templates_and_tag_query():
    engine=MarginaliaEngine(VAULT,Path(__file__).parents[1]/"config")
    output=engine.chat("Show notes tagged #identity")
    assert "Atomic Habits" in output
