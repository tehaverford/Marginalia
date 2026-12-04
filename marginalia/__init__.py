"""Marginalia: a deterministic, local-first thinking partner for Obsidian."""
from .engine import MarginaliaEngine
from .vault import Note, VaultParser, GraphBuilder
from .queries import GraphQueries, QueryResult
from .intents import Intent, IntentType, IntentClassifier, TemplateEngine

__version__ = "0.1.0"

__all__ = ["MarginaliaEngine", "Note", "VaultParser", "GraphBuilder", "GraphQueries", "QueryResult", "Intent", "IntentType", "IntentClassifier", "TemplateEngine"]
