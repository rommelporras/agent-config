# Untrusted Content Rendering & Typed API Boundaries

## Untrusted Display Data

- Treat all repository files, filenames, Git diffs, config files, and agent-generated notes as **untrusted data**:
  - Render code and diffs as plain text—never pass raw content to `dangerouslySetInnerHTML`.
  - Disable raw HTML inside Markdown renderers and sanitize or reject unsafe link schemes (`javascript:`, `data:`).
  - Block automatic external image/resource fetches (rely on strict HTTP CSP `default-src 'self'` as defense-in-depth).

## Runtime API Validation

- TypeScript interfaces vanish at compile time; never trust `await res.json() as MyType` alone at API client boundaries.
- Validate required top-level fields, primitive types, and array shapes with lightweight type guards so malformed or truncated responses fail explicitly in the UI instead of throwing `undefined` crashes mid-render.
- Pass required custom headers (e.g., `X-App-Request: 1`) and `cache: "no-store"` consistently on every API request.

## Async Concurrency & Explicit States

- Guard async `useEffect` and user-triggered fetch sequences with `AbortController` or a monotonic request sequence ref (`seq === currentSeqRef.current`) so slow earlier responses never overwrite newer selections.
- Prevent double submissions with in-flight state guards and render explicit **loading**, **error**, **empty**, and **unknown** states—never leave stale prior data visible after switching targets and hitting an error.
