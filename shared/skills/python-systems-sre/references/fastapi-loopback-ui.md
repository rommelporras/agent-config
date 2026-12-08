# FastAPI Loopback UI & Streaming Isolation

Load this reference when exposing a local web dashboard or HTTP API over a Python CLI/SRE core.

## Loopback-Only Binding & Thin Adapters

- Bind strictly to `127.0.0.1` (never `0.0.0.0` or `::`) for local operator portals, including WSL2-to-host-browser workflows.
- Keep FastAPI route handlers as thin adapters over the headless Python core—validate request/response schemas with Pydantic models and keep domain/cloud logic out of router modules.

## DNS-Rebinding & Localhost CSRF Guards

- Validate the incoming `Host` header against an exact configured allowlist (`127.0.0.1:<port>`, `localhost:<port>`) and ignore `X-Forwarded-*` and `Forwarded` headers completely.
- On mutating routes (`POST`, `PUT`, `PATCH`, `DELETE`), enforce exact `Origin` matching against the local server authority plus a non-simple custom request header (e.g., `X-Requested-With` or `X-App-Request`) or a per-session CSRF token to block cross-site localhost CSRF.
- Never enable permissive CORS (`allow_origins=["*"]`) or `allow_credentials=True` for wildcard/external origins.

## Async Isolation & SSE Streaming

- Run blocking `boto3`, `subprocess`, or synchronous filesystem calls off the async event loop (using `anyio.to_thread.run_sync`, `asyncio.to_thread`, or synchronous `def` endpoints) with bounded timeouts so health checks and concurrent requests stay responsive.
- Stream long-running operation status and progress via Server-Sent Events (`text/event-stream` / `StreamingResponse`) using bounded queues and explicit disconnect cleanup (`request.is_disconnected()` / cancellation handling).
