# Extending the Service

The service is designed so that new providers, data sources and matching
strategies can be added **without modifying the core**. The three extension
points are independent.

## 1. Add a federated provider (no code)

Any existing W3C-compatible service can be added purely through configuration:

```json
{
  "type": "federated",
  "id": "gnd",
  "endpoint": "https://lobid.org/gnd/reconcile"
}
```

Because `FederatedProvider` speaks the standard protocol generically, no
per-service implementation is needed.

## 2. Add a data-source adapter

Subclass `drecon.datasources.DataSource`:

```python
from drecon.datasources import DataSource
from drecon.models import Entity

class MyAPISource(DataSource):
    def __init__(self, **kwargs):
        super().__init__(id="myapi", name="My API",
                         type_id="https://schema.org/Thing", type_name="Thing")
        # ... store configuration

    async def load(self):            # connect / fetch metadata
        ...

    async def search(self, query, type_id=None, limit=None, filters=None):
        # return candidate Entity objects
        ...

    async def get(self, entity_id):
        # return a single Entity or None
        ...

    def properties(self):
        return [...]  # list[Property]
```

Register it in `drecon/datasources/factory.py`, add a matching
`DataSourceConfig` variant in `drecon/config.py`, and reference it from a
native provider's `datasource` config.

## 3. Add a matching strategy

Subclass `drecon.matching.MatchingStrategy` and register it by name:

```python
from drecon.matching import MatchingStrategy, register

@register("my_domain")
class MyDomainStrategy(MatchingStrategy):
    name = "my_domain"

    def score(self, query, entity):
        # return similarity in [0, 1]
        return ...

    # optional: override evaluate() to also expose features / matched_fields
```

Select it per provider in the config:

```json
{ "matching": { "strategy": "my_domain", "threshold": 0.7, "params": { "..." : "..." } } }
```

The generic `fuzzy_name` strategy is a good template; `movie` demonstrates a
domain-specific strategy that weights title + release year.

## 4. Add a new protocol version

Add a new FastAPI router and extend `ReconciliationProvider` with any new
operations, keeping the W3C v0.2 router untouched. The provider interface
already isolates protocol concerns from mechanism concerns.

## Guidelines

- Keep `Entity`/`Match` as the interchange format so every provider stays
  interchangeable.
- Preserve source identifiers and provenance (don't invent new ids when a
  standard one exists — e.g. IMDb `tt...`, TMDB ids, Wikidata `Q...`).
- Respect external licences, authentication and rate limits inside adapters.
- Add unit tests with `httpx.MockTransport` for API-backed adapters and a
  fixture file for local sources, so tests stay hermetic.
