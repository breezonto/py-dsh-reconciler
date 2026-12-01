"""Representative agent-driven reconciliation workflow.

A self-contained client that talks to the running service over its REST API,
demonstrating how an agent (or any application) would use the service:

1. discover providers,
2. reconcile a batch of raw records against a provider,
3. for confident matches, look up the canonical entity and extend its data.

Usage::

    # start the service first
    drecon --host 127.0.0.1 --port 8000

    # then, from another terminal
    python examples/agent_workflow.py
    DRECON_URL=http://127.0.0.1:8000 python examples/agent_workflow.py
"""

from __future__ import annotations

import asyncio
import os

import httpx

BASE_URL = os.environ.get("DRECON_URL", "http://127.0.0.1:8000").rstrip("/")

# Raw, un-reconciled records an agent might have collected from somewhere.
RAW_RECORDS = [
    {"title": "Inception", "year": 2010},
    {"title": "The Dark Knight", "year": 2008},
    {"title": "Intersteller", "year": 2014},  # deliberate typo
    {"title": "The Godfather", "year": 1972},
]


async def main() -> None:
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        # 1. Discover providers.
        providers = {p["id"]: p for p in (await client.get("/api/v1/providers")).json()}
        movie = providers.get("movies")
        if movie is None:
            raise SystemExit("No 'movies' provider found. Is the service running?")
        print(f"Using provider '{movie['id']}' ({movie['mechanism']}) at {movie['rest_base']}")

        base = movie["rest_base"]
        for record in RAW_RECORDS:
            # 2. Reconcile the record.
            query = {"query": record["title"], "limit": 3}
            if record.get("year"):
                query["properties"] = [{"pid": "year", "v": record["year"]}]
            matches = (await client.post(f"{base}/reconcile", json=query)).json()

            top = matches[0] if matches else None
            if top is None or not top["candidate"]["match"]:
                print(f"  {record['title']!r:20} -> NO MATCH")
                continue

            candidate = top["candidate"]
            # 3. Extend the matched entity's data.
            extended = (
                await client.post(
                    f"{base}/extend",
                    json={"ids": [candidate["id"]], "properties": ["year", "director", "genre"]},
                )
            ).json()
            row = extended["rows"].get(candidate["id"], {})
            year = row.get("year", [{}])[0].get("int")
            director = ", ".join(v.get("str", "") for v in row.get("director", []))
            genre = ", ".join(v.get("str", "") for v in row.get("genre", []))

            print(
                f"  {record['title']!r:20} -> {candidate['id']} ({candidate['name']}, "
                f"{year}, {director}) [{genre}] score={candidate['score']}"
            )


if __name__ == "__main__":
    asyncio.run(main())
