# Humanizer Pattern Catalog

Adapted from `blader/humanizer` v5.0.2 (`MIT`), extended with technical-doc patterns (`§27`–`§29`). Patterns marked *weak alone* require other problems in the same passage before intervening. Hard locks in [SKILL.md](../SKILL.md) override every pattern below.

## A. Staging Instead of Stating

Check these five patterns first.

### 1. Not X but Y
Watch for "not just X, but Y", "less X, more Y", "rather than simply", clipped "no guessing", or a denial followed by a correction. Remove the negative half when it invents a position nobody took; keep real corrections where both halves inform the reader.

- **Before**: It's not just a faster build tool. It's a workflow upgrade that saves hours every week.
- **After**: The new build tool runs faster and saves hours every week.
- **Keep**: We didn't lose the backups. We lost the encryption keys.

### 2. One-Line Closers and Dramatic Fragments
Cut verdicts that restate the paragraph ("That is the real win", "Let that sink in", "This matters because...", trailing "Overall" / "Ultimately" morals). Combine tiny repeated fragments back into a plain sentence. Keep consequences the reader could not infer.

- **Before**: We cut cold starts in half. No hacks. No workarounds. That's the real win.
- **After**: We cut cold starts in half without adding workarounds.

### 3. Sayings That Sound Deep
Watch for "at its core", "what really matters", "the deeper issue", "the currency of", and "the architecture of". Replace faux-profound metaphors with what actually happens.

- **Before**: Trust is the currency of remote work. At its core, it's about keeping commitments across time zones.
- **After**: Remote teams depend on people keeping commitments across time zones.

### 4. Staged Run-Up Before the Point
Cut routine announcements ("I'm thrilled to announce", "Let's dive in", "Here's the thing", "Honestly?", "the part nobody tells you about"). Lead directly with the point. Keep real comparisons and reader warnings.

- **Before**: Here's what you need to know. Sharing a build folder saves space. The part nobody tells you about? One checkout can run another checkout's code.
- **After**: Sharing a build folder saves space, but one checkout can run another checkout's code.

### 5. Arguing With No One
Remove defenses against objections nobody raised ("I'm not saying", "don't get me wrong", "some might say", "a tempting approach would be"). Keep real design tradeoffs and actual alternatives considered.

- **Before**: I'm not saying documentation doesn't matter, but the issue is whether the reader can follow the steps.
- **After**: The issue is whether the reader can follow the steps.
- **Keep (design note)**: Restarting the service drops active sessions, so we rotate tokens in place.

## B. Rhythm by Rule

### 6. Forced Triads
Check each item in groups of three for a distinct idea. Cut padding added only to complete a trio, and watch for paragraphs repeating the same three-move sequence. Keep three real items with their order and priority intact.

- **Before**: The workshop offers connection, collaboration, and community. Bring a draft and swap with a partner.
- **After**: Bring a draft to the workshop. You'll swap with a partner and give each other feedback.

### 7. Repeated Sentence Openings
Combine consecutive sentences that mechanically repeat the same subject, or lead with the action. Keep intentional repetition for emphasis.

- **Before**: We checked the logs. We checked the config. We restarted the worker.
- **After**: We checked the logs and config, then restarted the worker.

### 8. Dashes as the Universal Connector *(weak alone)*
Replace repeated prose em dashes (`—`), spaced dashes, or double hyphens linking clauses with periods, colons, or commas. Keep table blanks (`| — |`), glossary/option separators (`- **Term** — ...`), deliberate pauses, quotes, and dashes inside code, flags, paths, URLs, or numeric ranges (`20–25 °C`, `pp. 12–18`).

- **Before**: The rollout — delayed twice already — starts Monday — assuming QA signs off.
- **After**: The rollout, already delayed twice, starts Monday if QA signs off.

### 9. Stacked Qualifiers *(weak alone)*
Collapse redundant hedges ("could potentially", "might arguably"). Preserve real uncertainty, safety notices, scope limits, legal conditions, and unverified warnings.

- **Before**: It could potentially be argued that the benchmark suggests latency is rising.
- **After**: The benchmark suggests latency may be rising.

### 10. Hyphenated Pairs Everywhere *(weak alone)*
Follow the repo's style guide. Simplify awkward modifiers ("a well-documented process" → "the process is well documented"), while keeping compound modifiers that prevent ambiguity.

### 11. Passive Voice and Missing Subjects *(weak alone)*
Name the actor when it clarifies responsibility or steps. Keep passive voice when the actor is unknown or irrelevant, and keep concise UI labels ("No configuration needed").

- **Before**: An error was made and you were charged twice. A refund was issued today.
- **After**: Sorry, we charged you twice. We refunded the extra charge today.

## C. Inflation and Borrowed Authority

### 12. Overused AI Words *(weak alone)*
Watch for clusters of vague praise and formal connectors: "additionally", "comprehensive", "crucial", "delve", "empower", "enduring", "foster", "furthermore", "intricate", "landscape", "leverage", "meaningful", "moreover", "pivotal", "quietly", "robust", "seamless", "showcase", "streamline", "tapestry", "testament", "underscore". Replace empty praise with concrete detail. Keep literal or precise technical uses.

- **Before**: Additionally, this comprehensive refactor delivers a seamless, production-grade CLI experience.
- **After**: This refactor removes duplicate routes and standardizes CLI error output.

### 13. Inflated Significance
Strip claims that ordinary work is a milestone, paradigm shift, or sweeping trend. End on the concrete result instead of an imagined reader's reaction.

- **Before**: Exporting a 2 GB file used to take 14 minutes. Now it takes 11. That's the kind of improvement that changes how teams think about work.
- **After**: Exporting a 2 GB file now takes 11 minutes, down from 14.

### 14. Vague Connection or Association
Name the concrete relationship instead of "associated with", "connected to", or "linked to" when known. Keep general wording only when the exact relation is unknown.

- **Before**: He was associated with Acme Corp, which he co-founded in 2021.
- **After**: He co-founded Acme Corp in 2021.

### 15. Shallow `-ing` Phrases
Cut trailing participle clauses ("highlighting", "underscoring", "reflecting", "symbolizing", "showcasing", "delivering") that add spin instead of facts. Keep real consequences.

- **Before**: Revenue grew 18% in Q3, underscoring strong execution and reflecting growing demand.
- **After**: Revenue grew 18% in Q3.

### 16. Sales Language
Replace hype ("breathtaking", "groundbreaking", "unmatched", "nestled in the heart of", "must-visit") with plain facts about what the product or guide does.

- **Before**: We're thrilled to unveil a seamless new way to manage your subscription.
- **After**: You can now pause your membership for up to three months.

### 17. Borrowed Authority
Replace vague appeals ("experts say", "observers note") with a named source and finding, or cut the appeal. Keep real citations, benchmarks, and relevant credentials.

- **Before**: Industry experts say long forms hurt conversion. In our test, 7 of 10 users dropped off at step three.
- **After**: In our test, 7 of 10 users dropped off at step three of the form.

### 18. Avoiding `is`, `are`, and `has`
Use plain verbs instead of "serves as", "stands as", "boasts", or "features" when meaning does not change.

- **Before**: The CLI serves as the main interface and features built-in retries.
- **After**: The CLI is the main interface and has built-in retries.

## D. Formatting by Rule

### 19. Bold as Decoration
Remove bold emphasis scattered across ordinary nouns in prose, and turn redundant bold-labeled bullets into plain prose when the label just repeats the sentence. **Keep** scannable bold lead-ins for glossaries, CLI options, parameters, steps, warnings, and comparisons (`- **Term** — ...`, `**Mode 1:**`).

- **Before**:
  - **Search:** Search now checks invoice numbers.
  - **Exports:** Exports now include refunds.
- **After**: You can now search by invoice number. Exports include refunds too.

### 20. Decorative Headings & Emojis
Remove decorative emojis in headings and bullets (`✅`, `🔴`, `🚀`, `💡`, `✨`), ornamental dividers, and repeated titles. **Keep** heading text verbatim by default so cross-doc `#anchor` links never break; only reword or strip emojis from headings when the user explicitly unlocks them. Always preserve GitHub task checkboxes (`- [ ]`, `- [x]`), status tokens (`OK`, `WARN`, `FAIL`, `SKIPPED`, `DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`, `BLOCKED`), README badges, and flow arrows (`→`, `↔`, `←`).

- **Before** *(bullet, or heading when explicitly unlocked)*: `- ✅ **Admin User:** seeded on first boot`
- **After**: `- **Admin User:** seeded on first boot`

### 21. Curly Quotation Marks *(weak alone)*
Use the file's existing quote style in new prose. Preserve existing direct quotations and their delimiters verbatim.

## E. Leftovers From the Chat and the Draft

### 22. Chatbot Residue
Remove assistant greetings, flattery, offers, and sign-offs in standalone docs ("Great question!", "You're absolutely right", "I hope this helps", "Want me to go deeper?"). Keep real requests in correspondence.

- **Before**: Great question! Here's a summary. The deadline moved to Thursday. Let me know if you'd like a deeper dive.
- **After**: The deadline moved to Thursday.

### 23. Knowledge-Limit Disclaimers and Guesses
Remove model-cutoff or search-limit chatter. Keep genuine record gaps, as-of dates, and unverified warnings when they affect accuracy.

- **Before**: Information about her early life is not publicly available, suggesting she prefers to keep a low profile.
- **After**: The sources say nothing about her early life.

### 24. Heading Repeated in the First Sentence
Under a heading like `## Uptime`, skip filler like "Uptime is critical." Keep an opener that adds information the heading does not state.

- **Before**: `## Uptime` followed by "Uptime is critical. We promise 99.9% uptime per 30-day month."
- **After**: `## Uptime` followed by "We promise 99.9% uptime per 30-day month (about 43 minutes of downtime)."

### 25. Writing About the Document Instead of Its Subject *(weak alone)*
Cut meta-narration that adds nothing ("the table below compares", "was added to replace"). Keep provenance, reproduction methods, table legends, and migration notes that readers need.

- **Before**: The figures in the table below are drawn from vendors' published prices. A blank indicates an unpublished price.
- **After**: Prices come from vendors' published lists. A blank means no price was published.

## F. Writing for the Wrong Reader

### 26. Re-Explaining What the Reader Knows
In a reply or follow-up doc, lead with the answer or decision and cut background the reader already supplied. In standalone guides, keep essential context.

- **Before**: As you know, we agreed we need 99% under 400 ms. Across 41,228 requests, 99.4% finished under 400 ms. So yes, we can ship today.
- **After**: Yes, we can ship today. Across 41,228 requests, 99.4% finished under 400 ms (target: 99%).

## G. Technical Docs & Guides Patterns

### 27. Wall-of-Text Info Dumps
Split dense paragraphs that cram 4+ unrelated facts (flags, defaults, totals, loading rules, troubleshooting links) into short paragraphs or scannable bullets. Keep every fact, command, and link intact.

- **Before**: One 10-line paragraph mixing CLI output rules, config flags, two execution modes, repo totals, troubleshooting, and a diagnostic command.
- **After**: A 1–2 sentence lead explaining what the command outputs, followed by concise bullets for modes, totals, and the diagnostic command link.

### 28. Parenthetical Caveat Pile-Ups
When a sentence or prerequisite bullet chains 2+ parenthetical notes or nested caveats, unpack them into a clean sub-bullet or a `> **Note:**` callout. Never drop caveats, version bounds, or unverified warnings.

- **Before**: Requires `grep -P` (and `flock` for hooks; without `-P` on stock macOS, untested, `scan.sh` fails closed and skips PCRE checks).
- **After**:
  - Requires GNU `grep -P` and `flock`.
  - Without GNU `grep -P` (such as stock macOS, untested), `scan.sh` fails closed and skips PCRE checks.

### 29. Repeated Cross-Reference Boilerplate
When consecutive steps repeat the same pointer verbatim ("See X for the full guide..."), state it once at the section header or end instead of repeating it under every step.

## Sources

- Upstream catalog: [blader/humanizer](https://github.com/blader/humanizer) (`v5.0.2`, MIT)
- [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing)
- [El Attar et al.](https://arxiv.org/abs/2606.04177) and [Rallapalli et al.](https://aclanthology.org/2026.findings-emnlp.1375/) on writing-signal variation across models and genres
