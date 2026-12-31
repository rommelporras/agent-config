# Upstream Provenance: `correct`

- **Repository**: `https://github.com/backnotprop/pstack`
- **Source Path**: `skills/correct/SKILL.md`
- **Skill Commit SHA**: `df856f4ac817b901fe667b34ee6a3abb234f04a3` (`2026-10-15T14:42:31Z`)
- **Repository `main` HEAD at Fetch**: `8b6f0a1f7f2bb11009816b76701f03ed5ebb56c7`
- **License**: MIT
- **Local Adaptation**: Removed `disable-model-invocation: true` (not documented in Antigravity's public `skills.md` frontmatter spec, though accepted as an optional boolean by this repo's validator for explicit-only repo-local skills; omitted here for cross-harness compatibility with explicit invocation encoded in `description` and Codex `agents/openai.yaml`), added negative trigger routing to `retro`, and aligned heading and phrasing with cross-harness `shared/skills/` conventions.
