import concurrent.futures, hashlib, time
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update, delete
from sqlalchemy.exc import DatabaseError
from engwatch.main import create_app
from engwatch.models import User, Link
from engwatch.store import ledger, previews
from engwatch.fixtures import DEMO_OWNER

CASE = "DEMO-005"
BASE = "/cases/" + CASE


@pytest.fixture
def env(tmp_path):
    a = create_app("sqlite:///" + str(tmp_path / "test.db"), demo=True, public=True)
    with TestClient(a) as client:
        yield client, a, a.state.svc


def prepared(client, vis="PRIVATE", text=None):
    args = {"visibility": vis, "version": "1.4"}
    d = client.post(BASE + "/draft", json=args).json()
    args["text"] = text or d["text"]
    p = client.post(BASE + "/draft", json=args)
    assert p.status_code == 200, p.text
    return dict(args, preview_hash=p.json()["preview_hash"], confirmed=True)


def test_list_and_refresh_and_prefs(env):
    c, a, s = env
    r = c.get("/cases/woe").json()
    assert len(r) == 8
    assert [x["evaluation"]["verdict"] for x in r[:3]] == ["READY_TO_UPDATE"] * 3
    assert (
        next(x for x in r if x["case"]["caseNumber"] == CASE)["evaluation"]["statuses"][
            "DEMOREQ-105"
        ]
        == "CANDIDATE"
    )
    t = c.get("/cases/woe", params={"target": "DemoSuite 1.5", "refresh": True}).json()
    assert len(t) == 6 and all(x["evaluation"]["verdict"] == "STILL_WAITING" for x in t)
    assert c.put("/me/preferences", json={"target": "DemoSuite 1.5"}).status_code == 200
    assert c.get("/me").json()["target"] == "DemoSuite 1.5"


def test_depth_one_cycles_and_missing(env):
    c, a, s = env
    i = s.jira.issues["DEMOREQ-204"]
    i.links = [
        Link(key="DEMOREQ-105", relation="relates to"),
        Link(key="DEMOREQ-104", relation="relates to"),
    ]
    s.jira.issues["DEMOREQ-104"].links.append(
        Link(key="DEMOOS-999", relation="is cloned by")
    )
    r = c.post("/cases/DEMO-004/evaluate", json={}).json()
    assert set(r["sources"]) == {
        "DEMOREQ-104",
        "DEMOREQ-204",
        "DEMOOS-999",
    } and "DEMOOS-999" in str(r["evaluation"]["scope_mismatch"])


def test_confirmation_exact_text_replay_and_immutable_audit(env):
    c, a, s = env
    b = prepared(c)
    assert len(s.case.fetch_case_comments(CASE)) == 2
    for change in [
        {"confirmed": False},
        {"confirmed": "true"},
        {"text": "changed"},
        {"preview_hash": "x" * 48},
        {"version": "1.5"},
        {"visibility": "PUBLIC"},
    ]:
        assert c.post(BASE + "/update", json={**b, **change}).status_code in {409, 422}
    assert c.post(BASE + "/update", json=b).status_code == 200
    assert c.post(BASE + "/update", json=b).status_code == 409
    assert len(s.case.fetch_case_comments(CASE)) == 3
    history = c.get("/audit").json()
    assert [i["action"] for i in history] == ["POSTED", "CONFIRMED"]
    assert history[0]["draft_hash"] == hashlib.sha256(b["text"].encode()).hexdigest()
    for q in (update(ledger).values(action="changed"), delete(ledger)):
        with pytest.raises(DatabaseError), s.store.engine.begin() as db:
            db.execute(q)


def test_binding_case_user_expiry_and_fresh_evidence(env):
    c, a, s = env
    b = prepared(c)
    assert c.post("/cases/DEMO-001/update", json=b).status_code == 409
    a.dependency_overrides[a.state.auth] = lambda: User(
        sub="other-sub", owner=DEMO_OWNER, name="Other", team="A"
    )
    assert c.post(BASE + "/update", json=b).status_code == 409
    a.dependency_overrides.clear()
    s.jira.issues["DEMOREQ-105"].status = "Blocked"
    assert c.post(BASE + "/update", json=b).status_code == 409
    b = prepared(c)
    with s.store.engine.begin() as db:
        db.execute(update(previews).values(expires=int(time.time()) - 1))
    assert (
        c.post(BASE + "/update", json=b).status_code == 409
        and c.get("/audit").json() == []
    )


def test_unknown_delivery_quarantined(env):
    c, a, s = env
    b = prepared(c)

    def ambiguous(*args):
        raise TimeoutError()

    s.case.post_case_comment = ambiguous
    assert c.post(BASE + "/update", json=b).status_code == 502
    assert c.get("/audit").json()[0]["action"] == "OUTCOME_UNKNOWN"
    assert c.post(BASE + "/update", json=prepared(c)).status_code == 409


def test_concurrent_replay(env):
    c, a, s = env
    b = prepared(c)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        statuses = list(
            pool.map(lambda _: c.post(BASE + "/update", json=b).status_code, range(2))
        )
    assert sorted(statuses) == [200, 409] and len(s.case.fetch_case_comments(CASE)) == 3


def test_ownership_rechecked_including_team_and_audit(env):
    c, a, s = env
    b = prepared(c)
    s.case.owners[CASE] = "alex"
    assert c.post(BASE + "/update", json=b).status_code == 404
    for lead, expected in ((False, 404), (True, 200)):
        a.dependency_overrides[a.state.auth] = lambda: User(
            sub="lead",
            owner=DEMO_OWNER,
            name="Lead",
            team="A",
            lead=lead,
            team_owners=["alex"],
        )
        assert c.post(BASE + "/evaluate", json={}).status_code == expected
    s.case.cases[CASE].isClosed = True
    assert c.post(BASE + "/evaluate", json={}).status_code == 404


def test_public_safe_by_construction_and_never_flips(env):
    c, a, s = env
    b = prepared(c, "PUBLIC")
    assert "DEMOREQ" not in b["text"] and "We cannot commit" in b["text"]
    for extra in [
        "DEMOREQ-105",
        "Internal investigation content",
        "We promise delivery next Friday.",
    ]:
        assert (
            c.post(
                BASE + "/draft",
                json={"visibility": "PUBLIC", "text": b["text"] + " " + extra},
            ).status_code
            == 422
        )
    assert c.post(BASE + "/update", json=b).status_code == 200
    assert s.case.fetch_case_comments(CASE)[-1].visibility == "PUBLIC"
    s.public = False
    assert c.post(BASE + "/draft", json={"visibility": "PUBLIC"}).status_code == 403
    private = prepared(c)
    assert c.post(BASE + "/update", json=private).status_code == 200
    assert s.case.fetch_case_comments(CASE)[-1].visibility == "PRIVATE"


def test_no_cross_origin_mutation(env):
    c, _, _ = env
    assert (
        c.post(
            BASE + "/draft",
            headers={"Origin": "https://other.invalid"},
            json={"visibility": "PRIVATE"},
        ).status_code
        == 403
    )


def test_triage_escalation_is_not_priority_or_delivery(env):
    c, _, s = env
    rows = c.get("/engineering/triage").json()
    assert rows[0]["case_id"] == "DEMO-008"
    row = rows[0]
    assert row["escalation"] == "ESCALATED" and row["impact"] == "DEGRADED"
    assert (
        row["case_status"] == "Waiting on Engineering"
        and row["target"] == "DemoPlatform 2.2"
    )
    assert (
        row["issues"][0]["work_type"] == "Backport"
        and row["issues"][0]["priority"] == "Medium"
    )
    assert (
        row["verdict"] == "STILL_WAITING"
        and s.jira.issues["DEMOPLAT-108"].priority == "Medium"
    )
    assert (
        next(x for x in rows if x["case_id"] == "DEMO-005")["escalation"]
        == "NOT_ESCALATED"
    )
    assert (
        next(x for x in rows if x["case_id"] == "DEMO-002")["escalation"] == "UNKNOWN"
    )
    assert (
        len(s.case.fetch_case_comments("DEMO-008")) == 2
        and c.get("/audit").json() == []
    )


def test_engineering_reads_only_scoped_redacted_triage(env):
    c, a, s = env
    s.case.owners["DEMO-008"] = "team-alpha"
    viewer = User(
        sub="triager",
        owner="",
        name="Reviewer",
        team="Product engineering",
        support_access=False,
        triage_owners=["team-alpha"],
    )
    a.dependency_overrides[a.state.auth] = lambda: viewer
    response = c.get("/engineering/triage")
    assert response.status_code == 200
    rows = response.json()
    assert [r["case_id"] for r in rows] == ["DEMO-008"]
    assert set(rows[0]) == {
        "case_id",
        "case_status",
        "severity",
        "escalation",
        "impact",
        "target",
        "verdict",
        "last_modified",
        "issues",
        "missing_issue_count",
    }
    assert set(rows[0]["issues"][0]) == {
        "key",
        "work_type",
        "status",
        "priority",
        "fix_versions",
    }
    assert not c.get("/me").json()["public_enabled"]
    assert c.get("/audit").status_code == 403 and c.get("/cases/woe").status_code == 403
    assert c.post("/cases/DEMO-008/evaluate", json={}).status_code == 403
    assert (
        c.post("/cases/DEMO-008/draft", json={"visibility": "PRIVATE"}).status_code
        == 403
    )
    assert (
        c.post(
            "/cases/DEMO-008/update",
            json={
                "version": "2.2",
                "text": "x",
                "visibility": "PRIVATE",
                "preview_hash": "x" * 40,
                "confirmed": True,
            },
        ).status_code
        == 403
    )
    assert c.put("/me/preferences", json={"target": None}).status_code == 403
    # Removing authorization must apply even with a populated snapshot cache.
    viewer.triage_owners = []
    assert (
        c.get(
            "/engineering/triage?owner=team-alpha", headers={"X-Role": "support-lead"}
        ).json()
        == []
    )


def test_dual_role_triage_grant_never_broadens_support_scope(env):
    c, a, s = env
    s.case.owners["DEMO-008"] = "other-owner"
    reviewer = User(
        sub="dual",
        owner=DEMO_OWNER,
        name="Reviewer",
        team="Support",
        triage_owners=["other-owner"],
    )
    a.dependency_overrides[a.state.auth] = lambda: reviewer
    assert "DEMO-008" in {r["case_id"] for r in c.get("/engineering/triage").json()}
    assert "DEMO-008" not in {
        r["case"]["caseNumber"] for r in c.get("/cases/woe").json()
    }
    assert (
        c.post("/cases/DEMO-008/draft", json={"visibility": "PRIVATE"}).status_code
        == 404
    )
