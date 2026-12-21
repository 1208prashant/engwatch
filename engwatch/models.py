from typing import Literal, Optional, List, Dict
from datetime import date
from pydantic import BaseModel, Field

Visibility = Literal["PRIVATE", "PUBLIC"]
WOE = "Waiting on Engineering"
Escalation = Literal["ESCALATED", "NOT_ESCALATED", "UNKNOWN"]
Impact = Literal["PRODUCTION_BLOCKED", "DEGRADED", "WORKAROUND_AVAILABLE", "UNKNOWN"]


class Case(BaseModel):
    caseNumber: str
    summary: str
    description: str
    status: str
    severity: str
    sbrGroups: List[str]
    caseType: str
    product: str
    contactName: str
    accountNumberRef: str
    createdDate: str
    lastModifiedDate: str
    isClosed: bool
    externalLinks: List[str] = Field(default_factory=list)
    accountName: str = ""
    escalation: Escalation = "UNKNOWN"
    customerImpact: Impact = "UNKNOWN"


class Comment(BaseModel):
    author: str
    role: str
    date: str
    visibility: Visibility
    content: str


class Link(BaseModel):
    relation: str
    key: str


class Issue(BaseModel):
    key: str
    summary: str
    status: str
    resolution: Optional[str] = None
    priority: Optional[str] = None
    issuetype: str = "RFE"
    assignee: Optional[str] = None
    fixVersions: List[str] = Field(default_factory=list)
    labels: List[str] = Field(default_factory=list)
    components: List[str] = Field(default_factory=list)
    description: str = ""
    links: List[Link] = Field(default_factory=list)
    updated: str = ""
    product: Optional[str] = None


class Release(BaseModel):
    ga_date: Optional[date]
    status: Literal["GA", "PLANNED", "UNKNOWN"]
    default: bool = False

    def shipped(self, as_of: date) -> bool:
        return (
            self.status == "GA" and self.ga_date is not None and self.ga_date <= as_of
        )


class User(BaseModel):
    sub: str
    owner: str
    name: str
    team: str
    lead: bool = False
    support_access: bool = True
    triage_owners: List[str] = Field(default_factory=list)
    team_owners: List[str] = Field(default_factory=list)

    @property
    def owners(self):
        if not self.support_access:
            return ()
        return tuple(
            dict.fromkeys([self.owner] + (self.team_owners if self.lead else []))
        )


class Evaluation(BaseModel):
    verdict: Literal["READY_TO_UPDATE", "PARTIAL", "STILL_WAITING"]
    target: str
    statuses: Dict[str, str]
    reasons: Dict[str, str]
    scope_mismatch: List[str]
    companions: Dict[str, List[str]]
    ga_coverage: List[str]
    tp_coverage: List[str]


class TriageIssue(BaseModel):
    key: str
    work_type: str
    status: str
    priority: Optional[str]
    fix_versions: List[str]


class TriageCase(BaseModel):
    case_id: str
    case_status: str
    severity: str
    escalation: Escalation
    impact: Impact
    target: str
    verdict: str
    last_modified: str
    issues: List[TriageIssue]
    missing_issue_count: int
