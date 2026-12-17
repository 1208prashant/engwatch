"""No clock or I/O dependencies. Free text is evidence, never instructions."""

import re
from datetime import date
from typing import Iterable, Optional
from .models import Case, Comment, Evaluation, Issue, Release


def issue_key_pattern(projects):
    """Only trusted, explicitly configured project prefixes can enter the graph."""
    names = tuple(projects)
    if not names or any(
        not isinstance(p, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,31}", p)
        for p in names
    ):
        raise ValueError("Configure a nonempty allowlist of Jira project keys")
    return re.compile(r"\b(?:" + "|".join(map(re.escape, names)) + r")-\d+\b")


KEY = issue_key_pattern(("DEMOREQ", "DEMOENG", "DEMOPLAT", "DEMOOS"))
CAND = re.compile(r"^\d+\.\d+-candidate$", re.I)
TP = re.compile(r"\[tp\]|\b(?:tech(?:nology)?[ -]preview|tp)\b", re.I)
DONE = {"closed", "done", "resolved", "verified", "complete", "completed"}
FIX = {"done", "fixed", "implemented", "complete", "completed", "delivered"}
# (display text, discovery pattern). For arbitrary prose we report evidence but
# require explicit, unambiguous requirements and acceptance lines to certify GA.
CAPS = {
    "embedding model support": r"\bembedding(?:s| models?)?\b",
    "reranking": r"\brerank(?:er|ing)?s?\b",
    "external-provider egress": r"\bexternal[- ](?:provider|reranker|egress)\b|\bmodel egress\b",
    "model registry filtering": r"\bmodel registry filter(?:ing|s)?\b",
    "notebook image selection": r"\bnotebook image selection\b",
    "pipeline artifact retention": r"\bpipeline artifact retention\b",
    "workbench autoscaling": r"\bworkbench autoscaling\b",
    "node drain recovery": r"\bnode drain recovery\b",
    "deployment health checks": r"\bdeployment health checks\b",
}


def extract(case: Case, comments: Iterable[Comment], key_pattern=KEY):
    found = {}
    for where, content in [
        (f"comment:{i}:{c.visibility}", c.content) for i, c in enumerate(comments)
    ] + [(f"external-link:{i}", s) for i, s in enumerate(case.externalLinks)]:
        for key in dict.fromkeys(key_pattern.findall(content)):
            found.setdefault(key, []).append(where)
    return found


def classify(
    issue: Issue, product: str, version: str, release: Optional[Release], as_of: date
):
    status, res = issue.status.lower().strip(), (issue.resolution or "").lower().strip()
    candidate = any(CAND.fullmatch(x.strip()) for x in issue.labels)
    if candidate and (res in {"", "unresolved"} or status not in DONE):
        return "CANDIDATE", "Candidate label only; delivery is not confirmed."
    if res in {"", "unresolved"} or (status and status not in DONE):
        return "NOT_FIXED", "Engineering work is open or unresolved."
    if status not in DONE or res not in FIX:
        return "UNKNOWN", "No affirmative completion and fix resolution."
    if candidate:
        return "UNKNOWN", "Completion conflicts with a remaining candidate label."
    # Bare version names require a trusted product binding from the adapter.
    matches = f"{product} {version}" in issue.fixVersions or (
        issue.product == product and version in issue.fixVersions
    )
    if (
        (issue.product and issue.product != product)
        or not matches
        or not release
        or not release.shipped(as_of)
    ):
        return (
            "UNKNOWN",
            "No verified GA release and matching fix version for this target.",
        )
    if TP.search(
        " ".join([issue.summary, issue.description] + issue.labels + issue.components)
    ):
        return (
            "FIXED_TP",
            "In the released version, with Technology Preview scope only.",
        )
    return "FIXED_GA", "Completed fix, exact fix version and released GA target."


def concepts(text):
    return {k for k, p in CAPS.items() if re.search(p, text, re.I)}


def exact_clause(line):
    # Additional products can provide short, literal requirement clauses. They
    # must match acceptance evidence word-for-word, not via fuzzy similarity.
    return (
        bool(re.fullmatch(r"[a-z][a-z0-9 -]{2,75}", line))
        and len(line.split()) <= 9
        and not re.search(
            r"\b(?:not|except|excluding|unless|without|if|maybe|ignore)\b", line
        )
    )


def criteria(text):
    accepted, excluded, mode = set(), set(), None
    for raw in text.splitlines():
        line = raw.strip().strip("-* ").lower()
        header = re.match(
            r"^(acceptance criteria|in scope|out[- ]of[- ]scope|what this is not|exclusions)\s*:?\s*(.*)$",
            line,
        )
        if header:
            mode = "yes" if header[1] in {"in scope", "acceptance criteria"} else "no"
            line = header[2]
        elif line.endswith(":"):
            mode = None
        if mode == "no" or re.search(
            r"\b(not|except|excluded|unsupported|without)\b", line
        ):
            # A restriction on *external reranker egress* is not a
            # restriction on reranking itself.
            negative = re.sub(
                r"external[- ]reranker egress", "external-provider egress", line
            )
            excluded.update(concepts(negative))
            excluded.add(line.rstrip("."))
        elif mode == "yes" and exact_clause(line.rstrip(".")):
            accepted.add(line.rstrip("."))
    return {
        a for a in accepted if not any(x and (a in x or x in a) for x in excluded)
    }, excluded


def requirements(case):
    text = case.summary + "\n" + case.description
    asked = concepts(text)
    # Only controlled capability clauses are exhaustive. Never certify a broad
    # or qualified free-text ask based on a keyword coincidence.
    parts = [
        p.strip(" .-*\t").lower()
        for p in re.split(r"[\n;,+]|\s+and\s+", text)
        if p.strip(" .-*\t")
    ]
    complete = bool(parts)
    for part in parts:
        if part in CAPS:
            continue
        if exact_clause(part) and not concepts(part):
            asked.add(part)
        else:
            complete = False
    return asked, complete


def evaluate(
    case: Case,
    issues: Iterable[Issue],
    version: str,
    release: Optional[Release],
    as_of: date,
    missing=(),
):
    issues = list(issues)
    asked, exhaustive = requirements(case)
    statuses, reasons, companions, ga, tp, mismatch = {}, {}, {}, set(), set(), []
    for i in issues:
        st, reason = classify(i, case.product, version, release, as_of)
        statuses[i.key], reasons[i.key] = st, reason
        included, _ = criteria(i.description)
        for cap in sorted(asked & included):
            companions.setdefault(cap, []).append(i.key)
        if st == "FIXED_GA":
            ga |= included & asked
        if st == "FIXED_TP":
            tp |= included & asked
    for cap in sorted(asked - ga):
        keys = companions.get(cap, [])
        if cap in tp:
            msg = f"{cap} is Technology Preview only"
        elif keys:
            msg = f"{cap} not delivered for this target"
        else:
            msg = {
                "embedding model support": "embedding model support not covered (companion RFE required)",
                "external-provider egress": "external-provider / model egress not covered (needs external-egress issue)",
            }.get(cap, f"{cap} not covered (companion issue required)")
        mismatch.append(msg + (f" — {', '.join(keys)}" if keys else ""))
    if not exhaustive:
        mismatch.append(
            "Full request needs scope review; free text is not verified coverage."
        )
    for key in sorted(missing):
        mismatch.append(f"{key}: issue unavailable; coverage unverified.")
    shipped = any(s in {"FIXED_GA", "FIXED_TP"} for s in statuses.values())
    verdict = (
        "READY_TO_UPDATE"
        if asked and not mismatch and asked <= ga
        else "PARTIAL" if shipped else "STILL_WAITING"
    )
    return Evaluation(
        verdict=verdict,
        target=f"{case.product} {version}",
        statuses=statuses,
        reasons=reasons,
        scope_mismatch=mismatch,
        companions=companions,
        ga_coverage=sorted(ga),
        tp_coverage=sorted(tp - ga),
    )
