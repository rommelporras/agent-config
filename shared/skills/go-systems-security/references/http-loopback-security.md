# Loopback HTTP Security & Browser Isolation

## Single-Port Authority & Request Guards

- Derive listener bind (`127.0.0.1:<port>`), exact `Host` (`localhost:<port>`), and canonical `Origin` (`http://localhost:<port>`) from **one validated configured port**.
- Reject port `80` when browser `Host`/`Origin` omission would break exact authority checks.
- Ignore `X-Forwarded-*` and `Forwarded` headers completely.
- Reject non-canonical paths (`//`, `\\`, `..`, dotfiles, unescaped `RawPath` mismatches) and unlisted routes/methods fail-closed.

## Route Isolation Matrix

- **SPA shell (`GET /`, `/assets/*`)**: Exact `Host`, locally bundled assets via `embed.FS`, `Content-Security-Policy` with `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, zero CORS.
- **API reads (`GET /api/v1/*`)**: Exact `Host`, `Sec-Fetch-Site: same-origin`, custom header (e.g., `X-App-Request: 1`), `Cache-Control: no-store`, zero CORS, and strictly side-effect-free `GET`/`HEAD`.
- **API mutations (`POST`/`PUT`/`PATCH`/`DELETE /api/v1/*`)**: Exact `Host`, canonical `Origin`, `Sec-Fetch-Site: same-origin`, `Content-Type: application/json`, custom header, `Cache-Control: no-store`, zero CORS.
- **Preflight (`OPTIONS /api/v1/*`)**: Reject with `403 Forbidden` and zero `Access-Control-Allow-*` headers.

## Server Limits & Logging Hygiene

- Configure finite `ReadHeaderTimeout`, `ReadTimeout`, `WriteTimeout`, `IdleTimeout`, and `MaxHeaderBytes` on `http.Server`.
- Wrap request bodies with `http.MaxBytesReader`.
- Never log raw request bodies, handoff payloads, tokens, or sensitive file contents.
- Test browser isolation against the **compiled embedded binary**, never Vite dev servers or proxies.
