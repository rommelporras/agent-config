# Developer-Tool UX, Accessibility & Browser Verification

## Developer-Tool Hierarchy

- Prioritize readability, task hierarchy, and signal density over decorative gradients, marketing heroes, or elaborate animations.
- Use monospace fonts (`font-mono`) for paths, commit SHAs, IDs, diffs, and CLI commands.
- Never convey status by color alone—pair semantic colors with icons and explicit text labels (e.g., `unknown`, `blocked`, `stale`, `verified`).
- Show previews, diffs, and target identity before destructive or CLI-gated actions, and clearly distinguish private local data from sanitized/shareable outputs.
- Respect `prefers-reduced-motion` for any transitions or loading indicators.

## WCAG 2.2 AA & Compiled-Bundle Playwright Verification

- Verify the **compiled embedded binary** (never Vite dev servers/proxies) in headless Chromium with Playwright:
  - **Isolation & Security**: Confirm same-origin loads succeed, `frame-ancestors 'none'` blocks framing, cross-port/cross-site reads and mutations fail without leaking response bodies, and synthetic state remains untouched.
  - **Accessibility & Layout**: Assert zero console/CSP errors, automated `@axe-core/playwright` checks pass, visible `:focus-visible` rings on interactive elements, valid landmark/heading order (`h1` -> `h2`, `<nav aria-label>`), and zero horizontal overflow at both desktop (`1440x900`) and split-screen (`768x900`) viewports.
