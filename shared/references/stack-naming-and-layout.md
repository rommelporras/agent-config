# Stack Naming and Layout Reference

Use this reference during planning and semantic code reviews. Treat `~300` lines per file as a cohesion review threshold, not a mechanical split rule.

## Universal Naming & Module Rules

- **Ban opaque business variables**: Avoid `x`, `d`, `v`, `tmp`, `res` for domain values.
- **Allowed short technical identifiers**: Loop indices (`i`, `j`) and standard technical/Go idioms (`ctx`, `err`, `req`, `resp`, `id`, `url`, `w`, `r`, short Go method receivers).
- **Construct grammar**:
  - Functions/methods: imperative `verb + noun` (`parseManifest`, `verifySymlinkTarget`).
  - Booleans: `is`, `has`, `can`, `should`, `requires` prefixes (`isConverged`, `hasPendingDiff`).
  - Collections: pluralized nouns (`skillDirs`, `findings`, `users`).
- **Module boundaries**: Ban unowned dumping grounds (`utils.*`, `helpers.*`, `common.*`, `misc.*`). Prefer domain-focused modules (e.g., `formatCurrency.ts`, `manifestParser.py`).

## Comments
- **Keep**: Non-obvious "why" explaining invariants, safety/TOCTOU constraints, external schema quirks, or intentional compatibility guards.
- **Omit or delete**: Section banners, step narrations that duplicate self-describing code, and outdated notes. Update or remove affected comments in the same change.

## Language & Framework Idioms

### Python 3.12+
- **Identifiers**: `snake_case` modules, functions, variables (no `kebab-case.py` inside packages); `PascalCase` classes; `UPPER_SNAKE_CASE` module constants.
- **Layout**: Group by domain capability (`manifest.py`, `secret_scan.py`) rather than `utils.py`. Keep `main()` / CLI parsing thin and separate from pure domain logic.

### Go 1.24+
- **Identifiers**: Short, lowercase package names without stutter (`config.Loader`, not `config.ConfigLoader`); `New<Type>` constructors; 1–2 letter method receivers (`func (s *Store) Load(...)`).
- **Layout**: Flat, standard-library-first modular monolith packages; avoid premature `interfaces/`, `repository/`, or DI-container directories.

### Node.js / TypeScript
- **Identifiers**: `camelCase` functions/variables; `PascalCase` classes, interfaces, type aliases, enums; explicit domain filenames (`invoiceTotals.ts` over `helpers.ts`).
- **Layout**: Keep runtime boundary schemas/validators close to the API or CLI boundary they guard.

### React (Vite SPA)
- **Identifiers**: `PascalCase` component files and symbols (`ReviewPanel.tsx`); `use<Name>` custom hooks (`useDiffFilter.ts`).
- **Layout**: Co-locate feature components, hooks, and tests under feature folders. Keep Next.js RSC/Server Action patterns out of Vite SPAs.

### Next.js (App Router)
- **Identifiers & Layout**: Follow App Router segment files (`page.tsx`, `layout.tsx`, `loading.tsx`, `error.tsx`, `route.ts`). Isolate server-only data loaders (`server-only`) from `'use client'` interactive leaf components.
