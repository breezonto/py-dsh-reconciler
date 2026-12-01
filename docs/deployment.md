# Deployment

## Local development

```bash
# create an isolated environment and install (with dev/test dependencies)
uv venv .venv && source .venv/bin/activate
uv pip install -e ".[dev]"

# run the service
drecon --host 127.0.0.1 --port 8000

# with auto-reload for development
drecon --reload
```

Open http://127.0.0.1:8000/docs for the OpenAPI UI.

## Running the tests

```bash
uv pip install -e ".[dev]"
pytest               # full suite
pytest --cov=drecon  # with coverage
```

The test suite is hermetic: the native provider uses a tiny CSV fixture and
the federated provider uses `httpx.MockTransport`, so no network or API keys
are required. The protocol tests additionally validate responses against the
official W3C v0.2 JSON schemas bundled under `tests/schemas/`.

## Using `pip` instead of `uv`

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
drecon --host 127.0.0.1 --port 8000
```

## Production considerations

- Run under a WSGI/ASGI server such as `uvicorn` behind a reverse proxy
  (nginx/Caddy) that terminates TLS. Enable `--proxy-headers` in uvicorn if
  you rely on `X-Forwarded-*` so that the manifest advertises the correct
  public URLs:

  ```bash
  uvicorn drecon.app:create_app --factory --host 0.0.0.0 --port 8000 --proxy-headers
  ```

- Set `DRECON_CONFIG=/path/to/config.json` (or create `config.json`) and
  provide secrets via environment variables (`TMDB_API_KEY`, …).
- The built-in cache is in-memory and per-process; for a multi-worker
  deployment, either run a single worker or swap the cache for a shared
  backend (see `drecon/cache.py`).
- The service is intentionally stateless apart from its cache, so it scales
  horizontally.

## Docker (example)

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY . .
RUN pip install .
EXPOSE 8000
ENV DRECON_CONFIG=/app/config.json
CMD ["drecon", "--host", "0.0.0.0", "--port", "8000"]
```

```bash
docker build -t drecon .
docker run --rm -p 8000:8000 -e TMDB_API_KEY=... drecon
```

## Verifying the deployment

```bash
curl -s http://127.0.0.1:8000/                     # service index
curl -s http://127.0.0.1:8000/reconcile/movies     # W3C manifest
curl -s http://127.0.0.1:8000/api/v1/providers     # provider discovery
```

To check protocol compatibility interactively, register the service in the
community [Reconciliation Test Bench](https://reconciliation-api.github.io/testbench/)
or in OpenRefine.
