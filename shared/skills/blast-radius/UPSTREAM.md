# Upstream Provenance: `blast-radius`

- **Repository**: `https://github.com/backnotprop/pstack`
- **Source Path**: `skills/blast-radius/SKILL.md`
- **Skill Commit SHA**: `75cd8e69b29b5bc306e1ecc8d735950de5fb8323` (`2026-11-15T17:31:27Z`)
- **Repository `main` HEAD at Fetch**: `8b6f0a1f7f2bb11009816b76701f03ed5ebb56c7`
- **License**: MIT
- **Local Adaptation**: Removed `disable-model-invocation: true` (not documented in Antigravity's public `skills.md` frontmatter spec, though accepted as an optional boolean by this repo's validator for explicit-only repo-local skills; omitted here for cross-harness compatibility with explicit invocation encoded in `description` and Codex `agents/openai.yaml` where explicit-only), replaced Cursor-specific `arena`/`unslop`/`how`/`why` references with `investigate-first` and harness-neutral independent/specialist review guidance, added `/tmp` probe hygiene, and added negative triggers routing to `diff-review` and `milestone-signoff`.
