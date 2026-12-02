---
name: react-vite-ts
description: >-
  Implements, reviews, and tests React 19, TypeScript, Vite, and Tailwind CSS
  SPAs. Use for frontend components, typed API boundaries, untrusted content
  rendering, accessibility, and compiled-bundle Playwright verification.
---

# React + Vite + TypeScript SPA

Follow the Official Rules of React, Google TypeScript conventions, and `typescript-eslint` type-checked safety. Ignore Next.js-only patterns (Server Components, Server Actions, `next/*` imports) in Vite SPAs.

## Core Conventions

- **TypeScript**: Require `strict: true` and `noUncheckedIndexedAccess`; avoid unexplained `any`, `@ts-ignore`, or unchecked `as T` casts on external JSON.
- **React Purity**: Keep components functional and pure; derive values during render instead of duplicating state in `useEffect`; isolate side effects and clean up async work.
- **Styling & Primitives**: Reuse Tailwind semantic tokens and existing UI primitives (e.g., `shadcn/ui`) consistently across light/dark themes.

## References (Load Only When Relevant)

- Untrusted Markdown/diff rendering, runtime API validation, and async race guards: [untrusted-ui-and-api.md](./references/untrusted-ui-and-api.md)
- Developer-tool UI hierarchy, diff previews, WCAG 2.2 AA, and Playwright checks: [devtool-ux-and-a11y.md](./references/devtool-ux-and-a11y.md)

## Verification Gates

Run the project's configured frontend scripts from `package.json` plus hermetic real-browser verification against the **compiled embedded binary** (never Vite dev proxies):

```bash
npm run typecheck
npm run build
# Optional, when defined in package.json:
npm run lint
PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}" \
  HOME=/nonexistent GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 \
  GOCACHE=/tmp/go-build XDG_CACHE_HOME=/tmp/xdg-cache \
  make test-browser  # or the project's configured browser test script (e.g., npm run test:browser)
```
