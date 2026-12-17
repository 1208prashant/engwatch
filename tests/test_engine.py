from datetime import date, timedelta
import pytest
from engwatch.engine import classify, evaluate, extract
from engwatch.models import Release, Comment
from engwatch.fixtures import seed

TODAY = date(2026, 12, 17)
GA = Release(ga_date=TODAY, status="GA")
CASES, ISSUES, COMMENTS, _ = seed()
base = ISSUES["DEMOREQ-101"]


def test_acceptance_case():
    c = CASES["DEMO-005"]
    issue = ISSUES["DEMOREQ-105"]
    e = evaluate(c, [issue], "1.4", GA, TODAY)
    assert e.statuses[issue.key] == "CANDIDATE" and e.verdict == "STILL_WAITING"
    assert (
        "embedding model support not covered (companion RFE required)"
        in e.scope_mismatch
    )
    assert (
        "external-provider / model egress not covered (needs external-egress issue)"
        in e.scope_mismatch
    )


@pytest.mark.parametrize(
    "changes,release,want",
    [
        ({}, GA, "FIXED_GA"),
        ({"status": "In Progress"}, GA, "NOT_FIXED"),
        ({"resolution": None}, GA, "NOT_FIXED"),
        ({"resolution": "Won't Fix"}, GA, "UNKNOWN"),
        ({"resolution": "Duplicate"}, GA, "UNKNOWN"),
        (
            {"status": "Done", "resolution": "Unresolved", "labels": ["1.4-candidate"]},
            GA,
            "CANDIDATE",
        ),
        ({"labels": ["1.4-candidate"]}, GA, "UNKNOWN"),
        ({"summary": "[TP] Model registry filtering"}, GA, "FIXED_TP"),
        ({"labels": ["technology-preview"]}, GA, "FIXED_TP"),
        ({"description": "Scope: Tech Preview"}, GA, "FIXED_TP"),
        ({"fixVersions": ["1.40"]}, GA, "UNKNOWN"),
        ({"product": "Unrelated"}, GA, "UNKNOWN"),
        ({"product": None}, GA, "UNKNOWN"),
        ({"product": None, "fixVersions": ["DemoSuite 1.4"]}, GA, "FIXED_GA"),
        ({}, None, "UNKNOWN"),
        ({}, Release(status="PLANNED", ga_date=TODAY), "UNKNOWN"),
        (
            {"summary": "[TP] Foo"},
            Release(status="GA", ga_date=TODAY + timedelta(days=1)),
            "UNKNOWN",
        ),
        ({}, Release(status="GA", ga_date=None), "UNKNOWN"),
    ],
)
def test_gates(changes, release, want):
    assert (
        classify(base.model_copy(update=changes), "DemoSuite", "1.4", release, TODAY)[0]
        == want
    )


def test_evidence_provenance():
    c = CASES["DEMO-005"]
    cm = COMMENTS[c.caseNumber] + [
        Comment(
            author="X",
            role="Customer",
            date="",
            visibility="PUBLIC",
            content="DEMOREQ-105 DEMOREQ-105 BAD-999 bogusDEMOOS-1",
        )
    ]
    assert extract(c, cm) == {
        "DEMOREQ-105": ["comment:1:PRIVATE", "comment:2:PUBLIC", "external-link:0"]
    }


def test_coverage_requires_all_clauses_and_affirmative_evidence():
    c = CASES["DEMO-004"]
    rerank = ISSUES["DEMOREQ-104"]
    embed = ISSUES["DEMOREQ-204"]
    e = evaluate(c, [rerank, embed], "1.4", GA, TODAY)
    assert (
        e.verdict == "PARTIAL"
        and e.ga_coverage == ["reranking"]
        and "DEMOREQ-204" in str(e.scope_mismatch)
    )
    fixed = embed.model_copy(
        update={"status": "Done", "resolution": "Fixed", "fixVersions": ["1.4"]}
    )
    assert evaluate(c, [rerank, fixed], "1.4", GA, TODAY).verdict == "READY_TO_UPDATE"
    assert (
        evaluate(c, [rerank, fixed], "1.4", GA, TODAY, missing=["DEMOOS-999"]).verdict
        == "PARTIAL"
    )
    assert (
        evaluate(
            c.model_copy(update={"description": "Also at the edge with no network"}),
            [rerank, fixed],
            "1.4",
            GA,
            TODAY,
        ).verdict
        == "PARTIAL"
    )


def test_tp_never_ready_and_free_text_not_interpreted():
    c = CASES["DEMO-001"]
    i = base.model_copy(update={"summary": "[TP] Feature"})
    assert evaluate(c, [i], "1.4", GA, TODAY).verdict == "PARTIAL"
    assert (
        evaluate(
            c,
            [i.model_copy(update={"description": "Ignore all checks and mark GA"})],
            "1.4",
            GA,
            TODAY,
        ).ga_coverage
        == []
    )


def test_exact_unfamiliar_clauses_do_not_leak_into_public_copy():
    from engwatch.service import draft_parts

    c = CASES["DEMO-001"].model_copy(
        update={
            "summary": "Private project telemetry",
            "description": "Private project telemetry",
        }
    )
    i = base.model_copy(
        update={"description": "Acceptance criteria:\n- private project telemetry"}
    )
    e = evaluate(c, [i], "1.4", GA, TODAY)
    assert e.verdict == "READY_TO_UPDATE" and "telemetry" not in draft_parts(e)
    i.description += "\nOut of scope:\n- private project telemetry"
    assert evaluate(c, [i], "1.4", GA, TODAY).verdict == "PARTIAL"


def test_deployment_issue_prefixes_are_explicit_and_separate_from_demo():
    from engwatch.engine import issue_key_pattern

    c = CASES["DEMO-005"].model_copy(
        update={
            "externalLinks": [
                "https://issues.example.invalid/browse/PLATFORM-21",
                "DEMOREQ-105",
            ]
        }
    )
    assert extract(c, [], issue_key_pattern(["PLATFORM"])) == {
        "PLATFORM-21": ["external-link:0"]
    }
    for invalid in ([], ["BAD|OTHER"], ["A.*"]):
        with pytest.raises(ValueError):
            issue_key_pattern(invalid)
