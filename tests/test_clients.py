from types import SimpleNamespace
import json, time
import httpx, jwt, pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from starlette.requests import Request
from engwatch.auth import Auth
from engwatch.adapters import Jira, Hydra


def test_http_contract_visibility_and_jira_normalization():
    calls = []

    def gateway(req):
        calls.append((req.url.path, json.loads(req.content)))
        return httpx.Response(200, json={"preview_hash": "provider-value"})

    h = Hydra("https://gateway.invalid/rpc", "fixture")
    h.http.close()
    h.http = httpx.Client(
        base_url="https://mock/rpc/", transport=httpx.MockTransport(gateway)
    )
    h.post_case_comment(
        "123", "reviewed", h.preview_private_comment("123", "reviewed")["preview_hash"]
    )
    assert calls == [
        (
            "/rpc/preview_private_comment",
            {"case_number": "123", "comment_text": "reviewed"},
        ),
        (
            "/rpc/post_case_comment",
            {
                "case_number": "123",
                "comment_text": "reviewed",
                "preview_hash": "provider-value",
            },
        ),
    ]

    def jira(req):
        assert (
            req.url.path == "/rest/api/2/issue/DEMOREQ-105"
            and "comment" not in req.url.params["fields"]
        )
        return httpx.Response(
            200,
            json={
                "key": "DEMOREQ-105",
                "fields": {
                    "summary": "test",
                    "status": {"name": "Done"},
                    "resolution": {"name": "Fixed"},
                    "fixVersions": [{"name": "1.4"}],
                    "issuelinks": [
                        {
                            "type": {"inward": "is cloned by"},
                            "inwardIssue": {"key": "DEMOREQ-205"},
                        }
                    ],
                },
            },
        )

    j = Jira("https://jira.invalid", "fixture", {"DEMOREQ": "DemoSuite"})
    j.http.close()
    j.http = httpx.Client(base_url="https://mock/", transport=httpx.MockTransport(jira))
    i = j.fetch_jira_issue("DEMOREQ-105")
    assert (
        i.product == "DemoSuite"
        and i.resolution == "Fixed"
        and i.fixVersions == ["1.4"]
        and i.links[0].relation == "is cloned by"
    )


def test_oidc_verified_claims(monkeypatch):
    for name, value in {
        "OIDC_ISSUER": "https://id.invalid",
        "OIDC_AUDIENCE": "portal-api",
        "OIDC_CLIENT_ID": "spa",
        "OIDC_JWKS_URL": "https://id.invalid/jwks",
    }.items():
        monkeypatch.setenv(name, value)
    auth = Auth(False)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(
        auth.jwks,
        "get_signing_key_from_jwt",
        lambda t: SimpleNamespace(key=key.public_key()),
    )
    claims = dict(
        sub="u",
        iat=int(time.time()),
        exp=int(time.time()) + 300,
        iss=auth.issuer,
        aud=auth.aud,
        roles=["support-engineer"],
        scope="engwatch",
        case_owner="alice",
        team_owners=["bob"],
    )

    def request(changes):
        token = jwt.encode({**claims, **changes}, key, algorithm="RS256")
        return Request(
            {
                "type": "http",
                "headers": [(b"authorization", ("Bearer " + token).encode())],
            }
        )

    assert auth(request({})).owners == ("alice",)
    assert auth(request({"roles": ["support-lead"]})).owners == ("alice", "bob")
    for change in [
        {"aud": "spa"},
        {"iss": "https://other.invalid"},
        {"roles": []},
        {"exp": 1},
        {"scope": "openid"},
        {"team_owners": "bob"},
    ]:
        with pytest.raises(HTTPException):
            auth(request(change))
    eng = auth(
        request(
            {
                "roles": ["engineering-triage"],
                "case_owner": "",
                "triage_owners": ["alpha"],
                "team_owners": ["beta"],
            }
        )
    )
    assert (
        not eng.support_access and eng.owners == () and eng.triage_owners == ["alpha"]
    )
    assert auth(request({"triage_owners": ["alpha"]})).triage_owners == []
    assert auth(request({"roles": ["engineering-triage"]})).triage_owners == []
    with pytest.raises(HTTPException):
        auth(request({"roles": ["engineering-triage"], "triage_owners": "alpha"}))
