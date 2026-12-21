import json, threading, time
from datetime import datetime, timezone
from fastapi import HTTPException
from .models import WOE, TriageCase, TriageIssue
from .adapters import CaseClient, JiraClient, VersionClient
from .engine import CAPS, KEY, evaluate, extract
from .store import Store, canonical, digest, now, verdicts

RELATIONS = {
    "is cloned by",
    "clones",
    "relates to",
    "companion rfe",
    "is companion to",
    "is a companion of",
}
DISCLAIMER = "Enhancement requests and bug fixes are evaluated through the engineering release process. We cannot commit to a delivery date or target release."
OPENERS = [
    "Hello,",
    "Thank you for your patience.",
    "Here is an update on your support case.",
]
CLOSERS = [
    "Please let us know if you have any questions.",
    "We welcome your feedback.",
    "Thank you.",
]


def draft_parts(e):
    # Unrecognized exact-match clauses are internal evidence, never public copy.
    def public_names(items):
        return (
            ", ".join(items)
            if all(x in CAPS for x in items)
            else "requested functionality"
        )

    if e.verdict == "READY_TO_UPDATE":
        body = f"Generally available (GA) in {e.target}: {public_names(e.ga_coverage)}. Please verify that this meets your requirements in your environment."
    elif e.verdict == "PARTIAL":
        parts = []
        if e.ga_coverage:
            parts.append(
                f"Generally available (GA) in {e.target}: {public_names(e.ga_coverage)}."
            )
        if e.tp_coverage:
            parts.append(
                f"Available as Technology Preview, not GA, in {e.target}: {public_names(e.tp_coverage)}."
            )
        parts += ["We have not verified full coverage of your request.", DISCLAIMER]
        body = " ".join(parts)
    else:
        body = f"We have not verified a delivered fix for your request in {e.target}. We are continuing to track the engineering work. {DISCLAIMER}"
    return body


def validate_public(text, e):
    # An allow-list, not a key/PII blacklist. No case/issue free text is copied.
    body = draft_parts(e)
    if text not in {
        "\n\n".join(p for p in (a, body, b) if p)
        for a in ["", *OPENERS]
        for b in ["", *CLOSERS]
    }:
        raise HTTPException(
            422,
            "Public updates must use the verified assessment and approved greeting / closing. Use a private note for free text.",
        )


class Service:
    def __init__(
        self,
        case: CaseClient,
        jira: JiraClient,
        versions: VersionClient,
        store: Store,
        public=False,
        key_pattern=KEY,
    ):
        self.case, self.jira, self.versions, self.store, self.public = (
            case,
            jira,
            versions,
            store,
            public,
        )
        self.key_pattern = key_pattern
        self.active = {}
        self.mutex = threading.Lock()
        self.ttl = 45

    def scope(self, user):
        items = {}
        for owner in user.owners:
            for c in self.case.list_my_cases(owner, WOE):
                if c.status == WOE and not c.isClosed:
                    items[c.caseNumber] = (owner, c)
        return items

    def access(self, user, n):
        found = self.scope(user).get(n)
        if not found:
            raise HTTPException(404, "Case not in your active watchlist.")
        return found[0]

    def resolve(self, owner, n, target=None, fresh=False):
        mapping = self.versions.versions()
        cachekey = canonical([owner, n, target])
        today = datetime.now(timezone.utc).date()
        if not fresh:
            row = self.store.get(verdicts, cachekey)
            if row and row["expires"] > time.time():
                saved = json.loads(row["value"])
                if saved["as_of"] == today.isoformat():
                    return saved
        c = self.case.fetch_case_info(n)
        if c.isClosed or c.status != WOE or c.caseNumber != n:
            raise HTTPException(409, "Case changed; refresh the watchlist.")
        vs = mapping.get(c.product, {})
        v = target or next((v for v, r in vs.items() if r.default), "unmapped")
        if target and target not in vs and not (target == "unmapped" and not vs):
            raise HTTPException(422, "Unknown release for this product.")
        comments = self.case.fetch_case_comments(n)
        sources = extract(c, comments, self.key_pattern)
        issues = {}
        missing = set()

        def fetch(k, direct):
            if k in issues or k in missing:
                return
            try:
                i = self.jira.fetch_jira_issue(
                    k, include_links=direct, include_comments=False
                )
            except KeyError:
                missing.add(k)
                return
            if i.key != k:
                raise HTTPException(502, "Issue identity mismatch.")
            issues[k] = i

        for key in list(sources):
            fetch(key, True)
        for i in list(issues.values()):
            for link in i.links:
                if (
                    link.relation.lower().strip() in RELATIONS
                    and self.key_pattern.fullmatch(link.key)
                ):
                    ref = f"{i.key}: {link.relation}"
                    loc = sources.setdefault(link.key, [])
                    if ref not in loc:
                        loc.append(ref)
                    fetch(link.key, False)
        e = evaluate(c, issues.values(), v, vs.get(v), today, missing)
        data = {
            "case": c.model_dump(),
            "owner": owner,
            "issues": [i.model_dump() for i in issues.values()],
            "sources": sources,
            "comments": [x.model_dump() for x in comments],
            "evaluation": e.model_dump(),
            "version": v,
            "as_of": today.isoformat(),
            "checked": now(),
        }
        self.store.put(
            verdicts,
            cachekey,
            value=canonical(data),
            expires=int(time.time()) + self.ttl,
        )
        return data

    def listing(self, user, target=None, refresh=False, register=True):
        if register:
            with self.mutex:
                self.active[(user.sub, target)] = (user, time.monotonic())
        rows = []
        for n, (owner, c) in self.scope(user).items():
            ver = None
            if target:
                prod, _, ver = target.rpartition(" ")
                if c.product != prod:
                    continue
            data = self.resolve(owner, n, ver, refresh)
            rows.append(data)
        rank = {"READY_TO_UPDATE": 0, "PARTIAL": 1, "STILL_WAITING": 2}
        return sorted(rows, key=lambda r: rank[r["evaluation"]["verdict"]])

    def triage(self, user, fresh=False):
        # The identity provider grants engineering a dedicated list of support
        # owners. Do not reuse that wider scope for timelines or write APIs.
        owners = tuple(dict.fromkeys([*user.owners, *user.triage_owners]))
        seen, rows = set(), []
        for owner in owners:
            for listed in self.case.list_my_cases(owner, WOE):
                n = listed.caseNumber
                if n in seen or listed.isClosed or listed.status != WOE:
                    continue
                seen.add(n)
                snapshot = self.resolve(owner, n, fresh=fresh)
                c = snapshot["case"]
                issues = [
                    TriageIssue(
                        key=i["key"],
                        work_type=(
                            "Backport"
                            if "backport" in {x.lower() for x in i["labels"]}
                            else i["issuetype"]
                        ),
                        status=i["status"],
                        priority=i["priority"],
                        fix_versions=i["fixVersions"],
                    )
                    for i in snapshot["issues"]
                ]
                rows.append(
                    TriageCase(
                        case_id=n,
                        case_status=c["status"],
                        severity=c["severity"],
                        escalation=c.get("escalation", "UNKNOWN"),
                        impact=c.get("customerImpact", "UNKNOWN"),
                        target=snapshot["evaluation"]["target"],
                        verdict=snapshot["evaluation"]["verdict"],
                        last_modified=c["lastModifiedDate"],
                        issues=issues,
                        missing_issue_count=len(
                            set(snapshot["sources"]) - {i.key for i in issues}
                        ),
                    )
                )
        # Display order, not a Jira priority or a delivery commitment.
        rows.sort(key=lambda r: r.last_modified, reverse=True)
        rows.sort(key=lambda r: r.escalation != "ESCALATED")
        return rows

    def refresh_active(self):
        with self.mutex:
            self.active = {
                s: pair
                for s, pair in self.active.items()
                if time.monotonic() - pair[1] < 900
            }
            users = [(p[0], k[1]) for k, p in self.active.items()]
        self.store.prune()
        for user, target in users:
            try:
                self.listing(user, target=target, refresh=True, register=False)
            except Exception:
                continue  # Do not log sensitive upstream responses.

    def review(self, user, n, args, post=False):
        from .models import Evaluation

        owner = self.access(user, n)
        data = self.resolve(owner, n, args.version, True)
        if args.visibility == "PUBLIC" and (
            not self.public or data["version"] == "unmapped"
        ):
            raise HTTPException(403, "Public posting is not enabled for this target.")
        e = Evaluation(**data["evaluation"])
        body = draft_parts(e)
        suggested = "\n\n".join([OPENERS[0], body, CLOSERS[0]])
        if args.text is None:
            return {
                "text": suggested,
                "body": body,
                "openers": OPENERS,
                "closers": CLOSERS,
                "visibility": args.visibility,
                "evaluation": e,
            }
        if not args.text.strip():
            raise HTTPException(422, "Comment cannot be blank.")
        if args.visibility == "PUBLIC":
            validate_public(args.text, e)
        stable = {k: v for k, v in data.items() if k not in {"checked"}}
        binding = dict(
            user_id=user.sub,
            case_id=n,
            target=e.target,
            visibility=args.visibility,
            digest=digest(args.text),
            snapshot=digest(canonical(stable)),
        )
        if not post:
            preview = (
                self.case.preview_private_comment
                if args.visibility == "PRIVATE"
                else self.case.preview_public_comment
            )
            h = preview(n, args.text).get("preview_hash")
            if not isinstance(h, str) or not h:
                raise HTTPException(
                    502, "Missing upstream preview hash. Nothing posted."
                )
            token = self.store.create_preview(**binding, upstream=h)
            return {
                "preview_hash": token,
                "draft_hash": binding["digest"],
                "text": args.text,
                "visibility": args.visibility,
                "target": e.target,
                "expires_in": 300,
            }
        before = {
            "case_status": data["case"]["status"],
            "comment_count": len(data["comments"]),
        }
        op, h = self.store.claim(args.preview_hash, binding, before)
        try:
            fn = (
                self.case.post_case_comment
                if args.visibility == "PRIVATE"
                else self.case.post_public_comment
            )
            fn(n, args.text, h)
        except Exception:
            self.store.finish(
                op,
                binding,
                before,
                {"delivery": "unverified", "visibility": args.visibility},
                False,
            )
            raise HTTPException(
                502,
                "Delivery outcome unknown. Do not retry; reconcile with the audit trail.",
            ) from None
        self.store.finish(
            op,
            binding,
            before,
            {
                "case_status": before["case_status"],
                "comment_added": True,
                "visibility": args.visibility,
                "draft_hash": binding["digest"],
            },
            True,
        )
        return {"posted": True, "operation": op, "visibility": args.visibility}
