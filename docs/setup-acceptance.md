# Managed prompts and source intake checkpoint acceptance - 2026-11-30

## Verdict and scope

Accepted for a local checkpoint. Standards review: no remaining hard violation or
actionable judgement finding. Spec review: no remaining demonstrated finding or
scope creep. No application correction was required during final acceptance.
The prior Arabic derivative repair, regenerated digest, reporting serialization fix
and service-free smoke regression remain included.

This checkpoint includes the complete implementation, tests, configuration placeholders,
two static authoring prompt assets, nine blocked derivatives with provenance, an
offline dry-run tool and documentation. It excludes actual .env files, credentials,
caches, raw uploads, live drivers and sensitive request/export payloads.

## Configuration and activation distinction

| Mode | Behavior | Persistence |
| --- | --- | --- |
| Current normal defaults | Exact bundled baseline; tracing off; metadata-only default | Unchanged |
| Prior explicit staging verification | Remote baseline v1 and candidate v2 pins; audit-only tracing, full sampling, test environment | Did not edit .env or process-global environment |
| Later persistent activation | An operator explicitly selects FOURGOATS_PROMPT_SOURCE=langfuse and one label/version; tracing remains an independent choice | Separate deliberate configuration change, not performed here |

A numeric pin requires an absent/empty label; there is no implicit latest selector.
Activation uses the existing opt-in project loader and process-over-file precedence.
It is not production-label promotion or real-document approval. Existing SDK ownership
requires a new owning process rather than a hidden second client.

## Verification provenance

No live request or remote prompt/label operation was made during acceptance.
Application package bytes match the implementation verified by the prior 665 pure
and 49 SDK/mock/in-memory checks. Prior 102 focused review tests cover the Arabic
repair, its matching dry-run digest, approval gates, architecture and safe dispatch.
Type/dependency/lock/wheel/import and 18-case in-memory BM25 agreement remain carried
for unchanged runtime contents. PostgreSQL and real-E5 are earlier evidence, not
fresh acceptance checks. No model or service was started.

Retained live metadata and inspected driver paths support baseline v1/candidate v2
creation and exact readback, unchanged production labels, three actual Groq requests
with zero retries, zero prompt/provider calls without eligible evidence, four retrieved
and audited trace graphs and successful flush/owned HTTP cleanup. The second seed
pass is asserted by the retained driver and was observed succeeding in the prior
execution; its stdout result is recorded in the live report, while the JSON seed
file records the first pass only. No fresh remote check is claimed.

See setup-live-verification.md for observed trace URLs and synthetic outcomes, and
setup-verification.md for exact previous commands. These synthetic checks do not
certify real-corpus support, production capacity or current deployment applicability.
All nine real-source derivatives remain pending/held with no reviewer or trusted
approval. The per-draft gaps are in source-intake/approval-checklist.md.

## Commit gate and isolation

The final staged candidate must contain only the reviewed scope, match the verified
working files, pass git diff --cached --check and contain no protected credential
values or excluded artifacts. The staged tree is reviewed before one local commit:
feat(prompts): add managed prompts and reviewed source intake

No protected configuration, original main checkout, accepted architecture checkout,
production label or customer publication is changed by this checkpoint.


## Final staged gates

The final candidate contains 37 reviewed regular-text files. Every staged blob
matches its reviewed working file through the repository's existing clean/text
normalization. No protected credential value, actual .env, cache, raw upload,
temporary driver or sensitive request/export payload is included.

Fresh acceptance checks: the Arabic UTF-8/digest/publication-gate regression and
service-free server dispatch regression both passed (2 tests); the architecture
checker, Ruff lint and Ruff format check passed (205 Python files already formatted).
git diff --cached --check passed. No broad suite or live call was repeated.

The 102 focused-review, 665 pure, 49 SDK/mock/in-memory, existing type/lock/dependency/
wheel/reference-evaluation results and prior live audit are transparently reused
for unchanged runtime contents. No effective dates or approvals were invented.
