# EngWatch

EngWatch gives support and engineering a shared view of customer cases waiting on a fix. Support can check whether a requested capability shipped in the customer’s release before sending an update. Engineering can see how a problem affects the customer when deciding which fix or backport to prioritize in Jira. EngWatch does not set Jira priority, close cases, or send background comments.

## When to use it

| Situation | What the engineer can do |
| --- | --- |
| Preparing for a customer follow-up | Select the customer's target release. Check the fix version, release date, maturity, and requested scope before describing a fix as generally available. |
| One request spans several issues | Expand the case to see which requirements are covered, which are explicitly excluded, and which companion issues are still open. |
| A customer escalates an open bug | Compare the recorded customer impact with the linked issue’s status, priority, and fix versions in **Engineering triage**. |
| Reviewing a team queue | Filter by product, support group, account, or owner. Review several drafts in sequence, with a separate confirmation for each case. |
| Checking whether an update went out | Find the confirmation and delivery outcome in the append-only audit trail. An uncertain delivery is held for reconciliation, not retried automatically. |

## Support and engineering share an escalation queue

Support raises the bug in Jira and records customer impact and escalation in the case system. Engineering owns the fix or backport and its priority in Jira. **Engineering triage** brings the authorized waiting cases and their linked Jira work into the same portal, so a reviewer can see *why* a customer needs attention without waiting for support to relay another status update.

In the sandbox, open **Engineering triage** and filter to **Escalated**. `DEMO-008` shows degraded service beside `DEMOPLAT-108`, a backport in progress with Jira priority **Medium**. Its delivery verdict is still **Still waiting**. Engineering can use those facts to decide whether to reprioritize the work in Jira. An escalation does not change the Jira priority, promise a release, or send a customer message. Support can see the same escalation and impact fields when it expands the case.

**Engineering access.** `GET /engineering/triage` returns a read-only view of authorized cases in *Waiting on Engineering*. In live mode, an engineering-only reviewer needs the signed OIDC role `engineering-triage`, the API scope `engwatch`, and a `triage_owners` claim listing the support owners they may review. An empty or missing owner list grants no cases. The response excludes customer contacts, account identifiers, raw descriptions, and comments. This role cannot post updates or access the support audit trail.

**Escalation is a separate signal.** Map the case system’s structured `escalation` and `customerImpact` fields in the gateway. If either is unavailable, the queue shows **Not reported**; it does not infer an escalation from severity or comments. Escalated cases appear first for review, but Jira remains the source of engineering priority.

## Run the demo

The sandbox uses fictional cases, customers, issues, and releases. It needs no account, credentials, or external service. With Docker installed, run these commands from the repository root:

```sh
docker build -t engwatch .
docker run --rm -p 127.0.0.1:8000:8000 -v engwatch-demo:/data engwatch
```

Open **http://127.0.0.1:8000** for the watchlist, or **http://127.0.0.1:8000/#engineering-triage** for the escalation queue. The named volume retains demo notes and the audit trail between runs. The demo identity is not an authentication mechanism; keep the sandbox bound to loopback.

### Walk through a case

1. Search for **`DEMO-005`**. The example customer wants a search integration that includes reranking, embedding models, and external-provider egress.
2. Expand the row and inspect **`DEMOREQ-105`** for **DemoSuite 1.4**. It has a `1.4-candidate` label and `[TP]` in its title, but it is unresolved. The result is **Candidate / Still waiting**, even though the release itself is GA. The scope panel flags that embedding and external egress are not covered.
3. Select **Draft**, edit a private note, and preview it. Nothing is posted until you acknowledge the exact text and visibility and confirm. In the sandbox the note goes only to the local database.
4. Open **Audit trail** to see the operation. For comparison, inspect **`DEMO-001`**: its completed fix matches the released version and covers the requested capability, so it is **Ready to update**.

## How decisions are made

| Verdict | Required evidence |
| --- | --- |
| **Ready to update** | All identified requirements are covered at GA for the selected release, with no outstanding scope or evidence gaps. |
| **Partial coverage** | Some linked work shipped, but there is a gap, an unresolved scope question, or a Technology Preview limitation. |
| **Still waiting** | No delivery has been verified for the selected release. A candidate label is not delivery evidence. |

The engine is deterministic. It checks an affirmative completion and resolution, an exact version match, a verified GA release date as of the evaluation day, and feature maturity. It reads acceptance and exclusion clauses and follows companion links **one hop**. Ambiguous requests are flagged for review rather than silently treated as covered.

## Run from source

Use Python 3.11+ with SQLite 3.35+ and Node.js 22. The frontend build is served by FastAPI on the same origin.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
(cd frontend && npm ci && npm run build)
python -m uvicorn engwatch.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

**Tests:** run `python -m pytest -q` and `(cd frontend && npm test)`. The backend suite covers release gates, scope matching, authorization, preview expiry, replay, audit immutability, and ambiguous delivery. The tests also check engineering-only access, the limited fields returned by triage, and escalation filtering in the UI. To run the PostgreSQL integration test locally, supply `TEST_POSTGRES_URL` for a **disposable** database with schema creation privileges; without it, that test is skipped.

## Live deployment

Live mode requires a case gateway, Jira, a trusted release map, PostgreSQL, and an OIDC identity provider. **Public posting is disabled by default**. A private note never becomes public automatically. Live customer-visible updates require an approved public preview/post pair; only reviewed, policy-approved wording is accepted.

See the [operations guide](docs/operations.md) for the API contract, environment variables, database grants, and reconciliation procedure. [`.env.example`](.env.example) lists variable names and placeholders only. Keep credentials, production release maps, case exports, logs, and database snapshots outside the repository. Third-party notices are retained in [`THIRD-PARTY-NOTICES.txt`](frontend/public/THIRD-PARTY-NOTICES.txt).

## Project layout

| Path | Contents |
| --- | --- |
| `engwatch/engine.py` | Pure fix classification, issue extraction, and scope matching |
| `engwatch/adapters.py`, `engwatch/service.py` | Case, Jira, and version adapters; review and delivery workflow |
| `engwatch/auth.py`, `engwatch/store.py`, `engwatch/main.py` | Identity, persistence, audit records, and HTTP API |
| `frontend/src/` | React and TypeScript watchlist, engineering triage queue, evidence panel, release map, and audit view |
| `config/demo-releases.json`, `engwatch/fixtures.py` | Fictional data used by the sandbox |
| `tests/`, `frontend/tests/` | Backend and frontend regression tests |
