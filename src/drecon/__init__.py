"""Reconciler: an extensible entity reconciliation service.

This package implements a standalone reconciliation service exposing:

* the W3C Reconciliation Service API v0.2 (OpenRefine-compatible), and
* an agent-friendly extended REST API with OpenAPI documentation.

It supports two complementary reconciliation mechanisms behind a single
provider interface:

* **Federated reconciliation** — routing to existing W3C-compatible
  reconciliation services (e.g. Wikidata) over the standard protocol.
* **Native reconciliation** — matching against local datasets or external
  data APIs (e.g. TMDB) using pluggable data-source adapters and matching
  strategies.

Everything is kept independent of DeepSeek Harness and of any particular
client application.
"""

__version__ = "0.1.0"

__all__ = ["__version__"]
