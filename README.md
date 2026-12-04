# Marginalia

Marginalia is a local-first, deterministic graph companion for an Obsidian vault. It is **not an LLM or chatbot**: it uses explicit graph traversals, regular-expression intent rules, and Markdown templates you control. No API keys, network calls, embeddings, or model weights are used.

## Install

Requires Python 3.11+.

```bash
git clone <your-copy>
cd marginalia
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\\Scripts\\activate
pip install -e .
```

## Use

```bash
marginalia cli ~/Documents/MyVault --config ./config
marginalia tui ~/Documents/MyVault --config ./config
marginalia query ~/Documents/MyVault "What connects #identity and #environment?"
marginalia index ~/Documents/MyVault --output graph.graphml
```

The `--config` option accepts either a directory containing `templates.yaml` or the YAML file itself. The default templates are built in; YAML entries replace the defaults for the matching intent. Edit the templates, then use `/reload` in the interactive CLI to re-index. Template edits are loaded at engine startup; restart the interface to load changed templates.

### Interactive commands

- `/help` — command reference
- `/open TITLE` — display a note
- `/graph TITLE` — show a note's graph neighborhood
- `/tag TAG` — find notes with a tag
- `/bridge TAG_A TAG_B` — shortest paths between tag clusters
- `/stats` — vault statistics
- `/reload` — rebuild the index without restarting
- `/quit` — exit

Natural-language queries are matched against 12 rule-based intent types. If a request is ambiguous, use slash commands for predictable behavior.

## Architecture

1. **VaultParser** recursively reads Markdown, parses YAML frontmatter, extracts inline/frontmatter tags and wikilinks, then resolves links by exact title, basename, and RapidFuzz (`WRatio >= 85`).
2. **GraphBuilder** creates a NetworkX `MultiDiGraph`. Wikilinks are directed. Tag-cluster edges are inserted in both directions and weighted by the number of shared tags.
3. **GraphQueries** exposes named traversals: `neighbors`, `cluster_by_tag`, `opposing_tags`, `bridge_notes`, `concept_expansion`, and `search_notes`.
4. **IntentClassifier** uses regex patterns and extracts tags, quoted terms, and known note titles.
5. **TemplateEngine** fills YAML/ built-in templates from explicit query results and note metadata.

Every graph result is inspectable in Python. For example:

```python
from marginalia import MarginaliaEngine
engine = MarginaliaEngine("~/Documents/MyVault", "./config")
result = engine.queries.bridge_notes("identity", "environment", max_distance=3)
print(result.nodes)
print(result.edges)
print(result.metadata["bridges"])
```

## Extend

- **Templates:** add or override an intent key in `config/templates.yaml`. Available slots include `count`, `list`, `first_note`, `tag_a`, `tag_b`, `bridging`, `opposing`, `bridges`, `bridging_notes`, `tags`, `edges`, `excerpt`, and `content`.
- **Intent patterns:** pass `custom_rules={IntentType.YOUR_INTENT: [r"pattern"]}` to `IntentClassifier`, or edit `DEFAULT_PATTERNS`.
- **Graph queries:** add a method to `GraphQueries`, returning `QueryResult`, then route it in `MarginaliaEngine._execute_query`.
- **New intents:** add an `IntentType`, patterns, entity extraction, engine route, and a default YAML-compatible template.

## Tests

```bash
pip install pytest
pytest
```

A compact `test_vault/` demonstrates tags, backlinks, wikilinks, and bridge traversal.

## Notes and limitations

- All processing is local and deterministic. Runtime depends on vault size and tag density; pairwise tag-edge construction is quadratic in note count and may be worth optimizing for very large vaults.
- `watchdog` is included as a dependency for future file watching, but v1 uses explicit `/reload` rather than a background watcher.
- `index` exports a GraphML snapshot with scalar node/edge attributes.
- YAML templates are trusted local configuration; avoid untrusted template files.
