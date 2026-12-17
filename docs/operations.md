# Operations guide

## Delivery rules and limitations

* **CANDIDATE** wins over `[TP]` on an unresolved candidate. A remaining candidate label on completed work gives **UNKNOWN**. Neither case is shipped GA.
* **NOT_FIXED** means open or unresolved. Done-like status **and** an affirmative resolution (e.g. Fixed, Implemented) are required. Closed/Duplicate and Closed/Won't Fix are not fixes.
* **FIXED_TP / FIXED_GA** additionally require an exact target version and a release marked `GA` with `ga_date <= UTC today`. Bare versions require a trusted project→product binding; a qualified name such as `DemoSuite 1.4` must match exactly. No prefix matches, planned releases or candidate inference. A Technology Preview marker in issue summary, labels, components or description selects TP, never GA. A release's own GA state is distinct from the maturity of its features.
* The engine scans both case fields for requested capabilities and reads `Acceptance criteria:` / `In scope:` and `What this is NOT:` / `Out of scope:` / `Exclusions:` sections of issue descriptions. A clear line or bullet per capability gives the best evidence. Explicit exclusions override acceptance in that issue. Identified companions can cover those exclusions independently.
* Capability aliases identify gaps in the synthetic search-service example. For other products, short literal clauses can match acceptance evidence exactly. Ambiguous prose, unsupported qualifiers, missing issues or missing acceptance evidence **cannot establish complete GA coverage**. This is a deterministic, conservative matcher, not general semantic understanding. Extend the vocabulary and its tests for product-specific language. A human should review gaps rather than overriding an unknown into GA.
* **READY_TO_UPDATE** requires GA coverage for every identified sub-request, no unknown scope and no missing linked record. **PARTIAL** means some linked work shipped, but this rule failed (including TP-only work). **STILL_WAITING** means no verified delivery for the target. No release-note corroboration or automatic case-status transitions are implemented.
* The graph starts at the allowlisted keys in all comments and external links. It follows supported clone/related/companion links from **direct issues only**. Sources, including comment index and visibility, survive de-duplication. Missing linked records are surfaced, not silently treated as delivered.

## API and confirmation protocol

| Method / path | Input and meaning |
|---|---|
| `GET /cases/woe` | Authorized owner/team scope only. Optional `target=DemoSuite 1.4` selects and re-evaluates one product/release; `refresh=true` bypasses the read cache. Without target, use each product's configured default. |
| `POST /cases/{id}/evaluate` | `{"version":"1.4"}` → fresh case, evidence, timeline and evaluation. Version is relative to the case product. |
| `POST /cases/{id}/draft` | `{"version":"1.4","visibility":"PRIVATE"}` → non-mutating suggestion. Repeat with exact edited `text` to call upstream preview and receive opaque `preview_hash` plus the text's SHA-256 `draft_hash`. |
| `POST /cases/{id}/update` | Same `version`, `visibility` and `text`, plus `preview_hash` and boolean `confirmed:true`. Rejects missing confirmation, changes, stale evidence, replay and out-of-scope cases. |
| `GET /audit` | Up to 500 newest ledger events for cases still in the caller's authorized WoE list. Events persist even when a case subsequently leaves this view. |
| `GET /me`; `PUT /me/preferences` | Current identity, release map, public capability; save `{ "target": "DemoSuite 1.4" }` or `null` to reset the target. |
| `GET /auth/config` | Nonsecret browser OIDC settings. Demo-only OpenAPI UI at `/docs`. |

The **upstream preview hash** stays on the server. The client receives a random single-use reference (stored hashed) to that preview, bound to subject, case, visibility, target, exact text digest and fresh case/issue/comment evaluation. Re-check authorization and evidence on every preview and post. References expire after five minutes. Editing or changing visibility requires a new preview. The review screen sends only the immutable preview text on confirm.

The private adapter invokes `preview_private_comment` → `post_case_comment` with the returned upstream hash. Public requires a separately provisioned `preview_public_comment` → `post_public_comment` pair. There is **no fallback** between channels. Public content is allowlisted server-side: approved templates, verified target and curated public capability names only. Unknown exact-match phrases never appear in public drafts. This intentionally restricts arbitrary free-form public edits; a key regex alone cannot prevent internal notes from leaking. All upstream text is inert data: no executable instructions, HTML rendering of comments or issue-supplied outbound requests.

**Write ordering:** transactionally consume the preview, reserve the case and append `CONFIRMED`; commit; make one upstream call; append `POSTED` and unlock atomically. Successful delivery invalidates the case's other outstanding previews. Events record subject, case, UTC timestamp, operation ID, exact draft hash, before state and after state without duplicating private text in logs. A timeout or ambiguous failure appends `OUTCOME_UNKNOWN` and keeps the case locked. A crash after intent also leaves a lock. There is no automatic retry or exactly-once claim across separate systems.

**Reconciliation:** an authorized operator must inspect the operation, upstream timeline, visibility and draft digest and establish whether delivery occurred. Under change control, append a reconciliation event referencing the operation and documented outcome; remove the matching lock and outstanding previews for that case in the same transaction. Never modify/delete the original ledger events, unconditionally unlock a case, or retry an uncertain delivery. If delivery cannot be established, keep the lock. The UI cannot unlock cases.

## Live deployment contract

Live adapters require a separately provisioned case gateway and issue tracker. Validate the case gateway's visibility, hash validation, complete owner-scoped listing and success semantics against your deployment before enabling writes. Keep `ALLOW_PUBLIC=false` until separately approved. No production case, real SSO tenant, Jira instance or release calendar is bundled.

### PostgreSQL

Use a dedicated database, TLS, backups and a separately provisioned non-owner runtime role. Do not use the schema-owner account as the running service. Using a schema-owner DSN provided by your secret manager, run `python -m engwatch.init_db`; then have the DBA apply `deploy.sql` (substitute the actual runtime role). The runtime DSN must use `postgresql+psycopg://`. Live startup never auto-creates tables. The ledger has database triggers rejecting UPDATE/DELETE/TRUNCATE and the runtime role has only SELECT/INSERT on it. Trusted DB administrators can administer the database; use external WORM export/signing if protection from administrators is required. SQLite is for local testing only.

### Required environment

| Variable | Setting |
|---|---|
| `ENGWATCH_MODE` | `demo` (default) or `live`. Unknown values fail startup. |
| `DATABASE_URL` | PostgreSQL runtime DSN in live mode. SQLite demo file by default. |
| `HYDRA_GATEWAY_URL`, `HYDRA_TOKEN` | Trusted HTTPS gateway and server-side bearer credential. Map your real Hydra transport to the operations below. |
| `JIRA_URL`, `JIRA_TOKEN` | Required HTTPS Jira base URL, server-side bearer credential. REST API v2. |
| `JIRA_PROJECT_PRODUCTS` | Required trusted project allowlist and product mapping, e.g. `{"DEMOREQ":"DemoSuite","DEMOENG":"DemoSuite","DEMOPLAT":"DemoPlatform"}`. Do not infer product identity from customer text. |
| `RELEASE_MAP` | Required in live mode: operator-verified JSON file loaded into Postgres on startup. Restart after changing it; never use the fictional demo map for live decisions. |
| `OIDC_ISSUER`, `OIDC_JWKS_URL` | Trusted HTTPS issuer and pinned JWKS endpoint for RS256 access tokens. |
| `OIDC_CLIENT_ID`, `OIDC_AUDIENCE` | Public PKCE SPA client ID and a separate API audience. Register exact service origin + `/` as redirect URI. Configure IdP to issue API access tokens for that audience. |
| `OIDC_SCOPES` | Defaults to `openid profile engwatch`. API requires `engwatch` scope. |
| `ALLOW_PUBLIC` | Only `true` enables the separately configured public preview/post pair; default `false`. Never promotes private notes. |

The SPA uses Authorization Code + PKCE and session-scoped token storage. Backend checks signature, issuer, audience, expiry, issued-at, subject, roles and API scope. Configure **trusted IdP claim mappers** for `case_owner` (Hydra identity), `roles` (list with `support-engineer` or `support-lead`), `team` and `team_owners` (authoritative owner list). `name` is optional. Leads see only owners in their signed scope; engineer team claims do not widen access. Caller-supplied owner headers are ignored. Host API and SPA on one HTTPS origin, terminate TLS at a trusted proxy and do not log tokens, bodies or DSNs. Use secret injection; `.env.example` contains names only and is not automatically loaded.

**Gateway wire mapping:** `POST <HYDRA_GATEWAY_URL>/<operation>` with JSON argument names matching the supplied contract (`owner,status`; `case_number`; `case_number,comment_text`; or `case_number,comment_text,preview_hash`). Gateway returns the raw documented object/list, or a successful empty response for a completed post. Non-successful posts must use non-2xx status. A matching `post_case_comment` must mean **private**; the separate public operation must mean **public**. If your upstream preview normalizes text, the gateway must reject any difference, not silently rewrite it. `externalLinks` is an optional list of strings added by the adapter; normalize link objects there. The gateway must return all authorized matching cases (handle upstream pagination). Jira uses `/rest/api/2/issue/{key}` and `/rest/api/2/search` with explicit fields and typed normalization of status, resolution, version names and link direction.

**Release JSON** (schema example, not real delivery evidence):

```json
{"Demo Product":{"1.0":{"ga_date":"2020-01-01","status":"GA","default":true},"1.1":{"ga_date":null,"status":"PLANNED"}}}
```

Exactly one default per product; status `GA`, `PLANNED` or `UNKNOWN`. An absent map entry is never release evidence. The data owner is responsible for updating verified dates, product names and version mappings.

**Caching and refresh:** per-owner/case/target read snapshots have a 45-second TTL. Authorization is checked against the owner listing before cache access. The 60-second background worker refreshes actively viewed scopes/targets (active for 15 minutes) and prunes expired snapshots/previews. Refresh never posts. Run one worker per instance for the demo; multiple replicas share DB safety locks but may duplicate read refreshes. Cached timelines contain private data; apply infrastructure encryption, retention and least-privilege controls.
