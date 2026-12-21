"""Entirely synthetic sandbox data. No representations about actual releases."""

from .models import Case, Comment, Issue, Link, WOE

DEMO_OWNER = "demo-engineer"


def seed():
    rows = [
        (
            "DEMO-001",
            "Model registry filtering",
            "Example tenant A",
            "2",
            "DEMOREQ-101",
            "ga",
        ),
        (
            "DEMO-002",
            "Notebook image selection",
            "Example tenant B",
            "3",
            "DEMOENG-102",
            "ga",
        ),
        (
            "DEMO-003",
            "Pipeline artifact retention",
            "Example tenant C",
            "2",
            "DEMOENG-103",
            "tp",
        ),
        (
            "DEMO-004",
            "Reranking + embedding model support",
            "Example tenant A",
            "2",
            "DEMOREQ-104",
            "split",
        ),
        (
            "DEMO-005",
            "Search service integration",
            "Example tenant D",
            "1",
            "DEMOREQ-105",
            "candidate",
        ),
        (
            "DEMO-006",
            "Workbench autoscaling",
            "Example tenant B",
            "3",
            "DEMOREQ-106",
            "open",
        ),
        (
            "DEMO-007",
            "Node drain recovery",
            "Example tenant E",
            "2",
            "DEMOPLAT-107",
            "ga",
        ),
        (
            "DEMO-008",
            "Deployment health checks",
            "Example tenant F",
            "3",
            "DEMOPLAT-108",
            "open",
        ),
    ]
    cases, issues, comments, owners = {}, {}, {}, {}
    for idx, (num, title, acct, sev, key, kind) in enumerate(rows):
        product = "DemoPlatform" if key.startswith("DEMOPLAT") else "DemoSuite"
        ver = "2.2" if product == "DemoPlatform" else "1.4"
        at = f"2022-12-{16-idx:02d}T10:24:00Z"
        owner = DEMO_OWNER
        ask = (
            "Example tenant requests reranking, embedding model support and external-provider egress."
            if kind == "candidate"
            else title
        )
        cases[num] = Case(
            caseNumber=num,
            summary=title,
            description=ask,
            status=WOE,
            severity=sev,
            sbrGroups=[
                (
                    "DemoPlatform Platform"
                    if product == "DemoPlatform"
                    else "Service engineering"
                )
            ],
            caseType="Support case",
            escalation=(
                "ESCALATED"
                if num == "DEMO-008"
                else "NOT_ESCALATED" if num == "DEMO-005" else "UNKNOWN"
            ),
            customerImpact="DEGRADED" if num == "DEMO-008" else "UNKNOWN",
            product=product,
            contactName="Demo contact",
            accountNumberRef="TENANT-"
            + str(
                1
                + [
                    "Example tenant A",
                    "Example tenant B",
                    "Example tenant C",
                    "Example tenant D",
                    "Example tenant E",
                    "Example tenant F",
                ].index(acct)
            ),
            accountName=acct,
            createdDate="2022-10-12T09:00:00Z",
            lastModifiedDate=at,
            isClosed=False,
            externalLinks=[f"https://issues.example.invalid/browse/{key}"],
        )
        owners[num] = owner
        incl = "reranking" if kind in {"split", "candidate"} else title.lower()
        desc = "Acceptance criteria:\n- " + incl
        if kind in {"split", "candidate"}:
            desc += (
                "\nWhat this is NOT:\n- embedding models\n- external reranker egress"
            )
        issues[key] = Issue(
            key=key,
            summary=("[TP] " if kind in {"tp", "candidate"} else "") + title,
            product=product,
            status="In Progress" if kind in {"candidate", "open"} else "Done",
            resolution="Unresolved" if kind in {"candidate", "open"} else "Fixed",
            fixVersions=[] if kind in {"candidate", "open"} else [ver],
            labels=["1.4-candidate"] if kind == "candidate" else [],
            components=["Model serving" if product == "DemoSuite" else "Platform"],
            description=desc,
            priority="Major",
            updated=at,
            assignee="Engineering",
        )
        if num == "DEMO-008":
            issues[key].issuetype = "Bug"
            issues[key].labels = ["backport"]
            issues[key].priority = "Medium"
        if kind == "split":
            issues[key].links = [Link(relation="companion RFE", key="DEMOREQ-204")]
            issues["DEMOREQ-204"] = Issue(
                key="DEMOREQ-204",
                summary="Embedding model support",
                product=product,
                status="Open",
                resolution="Unresolved",
                description="Acceptance criteria:\n- embedding model support",
                updated=at,
            )
        comments[num] = [
            Comment(
                author="Customer",
                role="Customer",
                date="2022-10-12T09:00:00Z",
                visibility="PUBLIC",
                content="Please let us know when this capability is available.",
            ),
            Comment(
                author="Demo Engineer",
                role="Support engineer",
                date=at,
                visibility="PRIVATE",
                content=f"Demo tracking note: {key}. Check coverage against the selected release.",
            ),
        ]
    return cases, issues, comments, owners
