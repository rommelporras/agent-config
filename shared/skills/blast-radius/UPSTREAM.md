# Upstream Provenance: `blast-radius`

- **Repository**: `https://github.com/backnotprop/pstack`
- **Source Path**: `skills/blast-radius/SKILL.md`
- **Skill Commit SHA**: `75cd8e69b29b5bc306e1ecc8d735950de5fb8323` (`2026-11-15T17:31:27Z`)
- **Repository `main` HEAD at Fetch**: `8b6f0a1f7f2bb11009816b76701f03ed5ebb56c7`
- **License**: MIT
- **Local Adaptation**: Removed `disable-model-invocation: true` so `blast-radius` remains auto-invocable across Antigravity, Codex, and Claude (matching its `description` and `skills-guide.md`; this repo reserves explicit-only gating for explicit skills), replaced Cursor-specific `arena`/`unslop`/`how`/`why` references with `investigate-first` and harness-neutral independent/specialist review guidance, added `/tmp` probe hygiene, and added negative triggers routing to `diff-review` and `milestone-signoff`.
