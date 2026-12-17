"""Hydra contract behind a configurable internal gateway; Jira REST API v2."""

import hashlib, json, re
from typing import List, Protocol, Optional, Dict
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from fastapi import HTTPException
from pydantic import TypeAdapter
from .engine import issue_key_pattern
from .models import Case, Comment, Issue, Link, Release, WOE
from .fixtures import seed
from .store import now, releases


class CaseClient(Protocol):
    def list_my_cases(self, owner: str, status: str = WOE) -> List[Case]: ...
    def fetch_case_info(self, case_number: str) -> Case: ...
    def fetch_case_comments(self, case_number: str) -> List[Comment]: ...
    def preview_private_comment(self, case_number: str, comment_text: str) -> dict: ...
    def post_case_comment(
        self, case_number: str, comment_text: str, preview_hash: str
    ) -> None: ...
    def preview_public_comment(self, case_number: str, comment_text: str) -> dict: ...
    def post_public_comment(
        self, case_number: str, comment_text: str, preview_hash: str
    ) -> None: ...
class JiraClient(Protocol):
    def search_jira(
        self,
        query: str,
        project: Optional[str] = None,
        fields: Optional[List[str]] = None,
    ) -> List[dict]: ...
    def fetch_jira_issue(
        self, issue_key: str, include_links: bool = True, include_comments: bool = False
    ) -> Issue: ...
class VersionClient(Protocol):
    def versions(self) -> Dict[str, Dict[str, Release]]: ...


class Versions:
    def __init__(self, store):
        self.store = store

    def load(self, path):
        data = TypeAdapter(Dict[str, Dict[str, Release]]).validate_json(
            Path(path).read_text()
        )
        if not data or any(
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,64}", p)
            or not vs
            or any(not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", v) for v in vs)
            or sum(x.default for x in vs.values()) != 1
            for p, vs in data.items()
        ):
            raise ValueError(
                "Invalid release map or missing unique default per product"
            )
        self.store.put(
            releases,
            "active",
            value=TypeAdapter(Dict[str, Dict[str, Release]]).dump_json(data).decode(),
        )

    def versions(self):
        return TypeAdapter(Dict[str, Dict[str, Release]]).validate_json(
            self.store.get(releases, "active")["value"]
        )


class MockClients:
    def __init__(self, store):
        self.cases, self.issues, self.comments, self.owners = seed()
        self.store = store

    def list_my_cases(self, owner, status=WOE):
        return [
            c
            for n, c in self.cases.items()
            if self.owners[n] == owner and not c.isClosed and c.status == status
        ]

    def fetch_case_info(self, case_number):
        c = self.cases[case_number]
        posts = self.store.mock_comments(case_number)
        return (
            c.model_copy(update={"lastModifiedDate": posts[-1]["date"]}) if posts else c
        )

    def fetch_case_comments(self, case_number):
        return self.comments[case_number] + [
            Comment(**x) for x in self.store.mock_comments(case_number)
        ]

    def fetch_jira_issue(self, issue_key, include_links=True, include_comments=False):
        return self.issues[issue_key]

    def search_jira(self, query, project=None, fields=None):
        return [
            {k: v for k, v in x.model_dump().items() if not fields or k in fields}
            for x in self.issues.values()
            if (not project or x.key.startswith(project + "-"))
            and query.lower() in (x.key + " " + x.summary).lower()
        ]

    def _hash(self, n, text, vis):
        return hashlib.sha256(json.dumps([n, text, vis]).encode()).hexdigest()

    def preview_private_comment(self, n, comment_text):
        return {"preview_hash": self._hash(n, comment_text, "PRIVATE")}

    def preview_public_comment(self, n, comment_text):
        return {"preview_hash": self._hash(n, comment_text, "PUBLIC")}

    def _post(self, n, t, h, vis):
        if h != self._hash(n, t, vis):
            raise ValueError("Hash mismatch")
        self.store.mock_post(
            n,
            Comment(
                author="Support engineer",
                role="Support",
                date=now(),
                visibility=vis,
                content=t,
            ).model_dump(),
        )

    def post_case_comment(self, n, comment_text, preview_hash):
        self._post(n, comment_text, preview_hash, "PRIVATE")

    def post_public_comment(self, n, comment_text, preview_hash):
        self._post(n, comment_text, preview_hash, "PUBLIC")


def https(url):
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.password
        or u.query
        or u.fragment
    ):
        raise ValueError("A trusted HTTPS endpoint is required")
    return url.rstrip("/")


class Remote:
    def __init__(self, url, token):
        self.http = httpx.Client(
            base_url=https(url) + "/",
            headers={"Authorization": "Bearer " + token},
            timeout=12,
            follow_redirects=False,
            trust_env=False,
        )

    def call(self, method, path, **kwargs):
        try:
            r = self.http.request(method, path, **kwargs)
            if r.status_code == 404:
                raise KeyError("Not found")
            r.raise_for_status()
            if path in {
                "post_case_comment",
                "post_public_comment",
            } and r.status_code not in {200, 201, 204}:
                raise HTTPException(502, "Delivery not acknowledged as complete.")
            return r.json() if r.content else None
        except (httpx.HTTPError, ValueError):
            raise HTTPException(
                502, "Upstream service unavailable or invalid response."
            ) from None


class Hydra(Remote):
    def rpc(self, name, **body):
        return self.call("POST", name, json=body)

    def list_my_cases(self, owner, status=WOE):
        return TypeAdapter(List[Case]).validate_python(
            self.rpc("list_my_cases", owner=owner, status=status)
        )

    def fetch_case_info(self, case_number):
        return Case.model_validate(self.rpc("fetch_case_info", case_number=case_number))

    def fetch_case_comments(self, case_number):
        return TypeAdapter(List[Comment]).validate_python(
            self.rpc("fetch_case_comments", case_number=case_number)
        )

    def preview_private_comment(self, case_number, comment_text):
        return self.rpc(
            "preview_private_comment",
            case_number=case_number,
            comment_text=comment_text,
        )

    def post_case_comment(self, case_number, comment_text, preview_hash):
        self.rpc(
            "post_case_comment",
            case_number=case_number,
            comment_text=comment_text,
            preview_hash=preview_hash,
        )

    def preview_public_comment(self, case_number, comment_text):
        return self.rpc(
            "preview_public_comment", case_number=case_number, comment_text=comment_text
        )

    def post_public_comment(self, case_number, comment_text, preview_hash):
        self.rpc(
            "post_public_comment",
            case_number=case_number,
            comment_text=comment_text,
            preview_hash=preview_hash,
        )


class Jira(Remote):
    fields = [
        "summary",
        "status",
        "resolution",
        "priority",
        "issuetype",
        "assignee",
        "fixVersions",
        "labels",
        "components",
        "description",
        "issuelinks",
        "updated",
    ]

    def __init__(self, url, token, products):
        super().__init__(url, token)
        if not isinstance(products, dict):
            raise ValueError("JIRA_PROJECT_PRODUCTS must map project keys to products")
        self.key_pattern = issue_key_pattern(products)
        self.products = products

    def search_jira(self, query, project=None, fields=None):
        if project and not re.fullmatch(r"[A-Z][A-Z0-9_]+", project):
            raise ValueError("Invalid project")
        jql = f"project = {project} AND ({query})" if project else query
        return self.call(
            "GET",
            "rest/api/2/search",
            params={"jql": jql, "fields": ",".join(fields or self.fields)},
        )["issues"]

    def fetch_jira_issue(self, issue_key, include_links=True, include_comments=False):
        if not self.key_pattern.fullmatch(issue_key):
            raise KeyError("Unsupported issue key")
        fields = [x for x in self.fields if include_links or x != "issuelinks"] + (
            ["comment"] if include_comments else []
        )
        obj = self.call(
            "GET", f"rest/api/2/issue/{issue_key}", params={"fields": ",".join(fields)}
        )
        f = obj["fields"]
        links = []
        for link in f.get("issuelinks") or []:
            for direction in ("inward", "outward"):
                other = link.get(direction + "Issue")
                if other:
                    links.append(
                        Link(relation=link["type"][direction], key=other["key"])
                    )
        name = lambda k: (f.get(k) or {}).get("name")
        return Issue(
            key=obj["key"],
            summary=f["summary"],
            status=name("status") or "",
            resolution=name("resolution"),
            priority=name("priority"),
            issuetype=name("issuetype") or "Issue",
            assignee=(f.get("assignee") or {}).get("displayName"),
            fixVersions=[x["name"] for x in f.get("fixVersions") or []],
            labels=f.get("labels") or [],
            components=[x["name"] for x in f.get("components") or []],
            description=f.get("description") or "",
            links=links,
            updated=f.get("updated", ""),
            product=self.products.get(issue_key.split("-")[0]),
        )
