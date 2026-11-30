# Bounded live managed-prompt verification - 2026-11-29

## Observed result

Live verification passed using approved fictional synthetic evidence only.
Langfuse prompt-list authentication returned HTTP 200. Three real Groq generation
requests succeeded on the pinned openai/gpt-oss-20b model with provider retries zero.
The fourth permitted call was not used. No application or dependency change was needed.

The dedicated 4goats/grounded-answer name was absent before creation. Baseline v1
was created with the baseline label; candidate v2 was created with staging. Both
chat contents matched their prepared files on numeric-version and label readback.
A second seed pass reused both versions and issued zero creates. No production
label existed before or after; no production label was created or moved. Lost create
acknowledgements are reconciled by readback rather than a repeated POST; none were
encountered in this run.

Both numeric versions were fetched through the actual owned SDK client. SDK compile
and application compile matched for pre-serialized data containing prompt-like braces.
No recursive expansion occurred. Actual generation metadata and retrieved observation
promptName/promptVersion matched the selected numeric snapshot for each real call.

## Configuration provenance

All four required variables were present through the existing explicit project-file
opt-in at E:/4goats-assistant-setup/.env:
FOURGOATS_GROQ_API_KEY, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_BASE_URL.
All four sources were project_file; no allowlisted process variables overrode the
file. Values were never printed, copied to command arguments or placed in reports.

Other prompt/tracing options are currently default_or_unset in normal configuration.
Normal application defaults remain bundled prompts and tracing disabled. The live
audit explicitly selected the observed remote numeric versions and constructed a
test tracing configuration: enabled, sample rate 1.0, capture_content false,
environment test. These audit-only overrides were announced before execution.
Neither .env nor process-global environment was changed. Credentials were passed to
CLI children through a copied environment using the effective existing loader values;
this did not alter configuration precedence or the parent environment.

This verification does not permanently activate managed prompts or tracing for the
normal CLI. Such activation uses the documented explicit variables, not a silent
configuration-file modification.

## Live cases and retrieved traces

| Case | Actual prompt version | Outcome | Groq calls | Prompt resolutions | Total tokens | Observations | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| baseline-supported | 1 | answered | 1 | 1 | 737 | 7 | [Retrieved trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/d0eda2cd552cf97f2977533400443b5f) |
| candidate-supported | 2 | answered | 1 | 1 | 1176 | 7 | [Retrieved trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/543ed11f93a30690ee539464ca167a9c) |
| candidate-unsupported | 2 | insufficient_evidence | 1 | 1 | 1092 | 7 | [Retrieved trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/8a0441cd961a7929a8907d4ee90ba70e) |
| no-eligible-evidence | N/A | insufficient_evidence | 0 | 0 | N/A | 3 | [Retrieved trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/4600ef0911c08e18e10a4062188aa652) |

Both supported answers contained the exact fictional fact and passed the existing
schema, citation/quote and pre/post authority checks. The unsupported case still had
one eligible evidence source and made one generation call; it correctly abstained
without factual claims. The no-eligible case used an explicitly withdrawn synthetic
publication and had zero selected sources, zero prompt resolutions and zero Groq calls.

These observations establish these bounded synthetic outcomes only. Quote matching
is not general semantic certification and the examples do not establish real-corpus
readiness or production capacity.

## Delivery, linkage, usage and privacy

The owned lifecycle flush succeeded. All four traces were retrieved through the
current observations CLI/API with explicit core/basic/metadata/model/usage/io/prompt/
trace-context field groups. Each retrieved trace ID and project ID was validated
before constructing its reported URL; URLs are based on actual inspected data.

Each generation trace contained seven observations with one answer root, retrieval,
context preparation, one actual generation, structured evidence validation and two
authority rechecks. The no-evidence trace had three stages and no generation or
prompt linkage, as expected. Prompt linkage and usage are N/A for that trace.

The three generation observations showed the exact prompt name and versions 1/2/2,
the approved model and positive actual token usage. Each observation graph's parent
links and required stage counts passed inspection. Input/output fields were empty,
user/session identities absent, and the exported rows contained none of the configured
credentials, raw synthetic source, distinctive synthetic fact, queries, compiled-data
markers or reasoning fields. No customer draft was loaded or sent to either provider.

Provider token usage:
- baseline-supported: 630 input, 107 output, 737 total.
- candidate-supported: 1051 input, 125 output, 1176 total.
- candidate-unsupported: 1052 input, 40 output, 1092 total.

One Langfuse SDK client owned prompt resolution, tracing and lifecycle composition.
Shutdown completed with status ready and the owned HTTP client closed. No exporter
or authentication failure was substituted with in-memory evidence.

## Procedure and retained evidence

The cached @langfuse/cli was used with npx --offline; no dependencies were installed.
CLI schema (API 4.83.0) and command help were discovered before authenticated reads
and writes. Prompt inspection was scoped to this exact name. At most one POST per
missing intended prompt was allowed; readback and a second seed pass established
idempotency. The observed endpoint is Langfuse Cloud; no self-hosted deployment version
was assumed or certified.

Task-owned drivers and sanitized result metadata remain ignored under
.cache/setup-live: live_support.py, seed_prompts.py, run_live.py,
prompt-inventory.json, prompt-seed-result.json, groq-budget.json, live-result.json,
configuration-sources.json, and CLI schema/help captures. Credentials are loaded
at runtime and are not embedded in those drivers.

The request boundary persists the four-call budget before each actual HTTP attempt,
uses the existing restricted Groq endpoint and explicitly zero transport/SDK retries.
The driver refuses to restart an already-attempted batch. Its initial import-path
failure occurred before client/request/budget initialization; correcting that local
driver path consumed no provider request and changed no application code.

No completed reviews, pure suites, SDK/mock suites or quality suites were repeated
without cause. The previously passing unchanged-code evidence remains carried;
the fresh evidence in this report is actual remote authentication, creation/readback,
compilation, synthetic provider calls, owned export and retrieved trace inspection.

## Isolation and remaining limits

No answering service, database server or model runtime was started. The only
publication catalog was a fresh disposable in-memory instance through existing
authorized publication/withdrawal interfaces, and the guarded reference reader was
an explicit evaluation double. This is not fresh PostgreSQL or real-E5 verification.

All real-source worksheets and nine derivatives remain unapproved and blocked.
No customer document was published or ingested, and no live evaluation dataset was
created from them. Per-document trusted approval, owner/revision/classification,
applicability/effective interval, release/role context and policy/support decisions
remain necessary. Docker and production capacity remain unverified.

All protected .env/settings hashes and the application package bytes remained
unchanged. Changes remain unstaged/uncommitted on codex/managed-prompts-and-corpus;
no merge, push, deployment or promotion occurred.
