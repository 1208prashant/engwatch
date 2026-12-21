export type Verdict = "READY_TO_UPDATE" | "PARTIAL" | "STILL_WAITING";
export type Fix =
  "FIXED_GA" | "FIXED_TP" | "CANDIDATE" | "NOT_FIXED" | "UNKNOWN";
export type Vis = "PRIVATE" | "PUBLIC";
export interface Ticket {
  caseNumber: string;
  summary: string;
  description: string;
  product: string;
  escalation?: import("./Triage").Escalation;
  customerImpact?: import("./Triage").Impact;
  accountName: string;
  accountNumberRef: string;
  severity: string;
  sbrGroups: string[];
  lastModifiedDate: string;
  status: string;
}
export interface Issue {
  key: string;
  summary: string;
  status: string;
  resolution: string | null;
  fixVersions: string[];
  labels: string[];
  description: string;
  components: string[];
}
export interface Evaluation {
  verdict: Verdict;
  target: string;
  statuses: Record<string, Fix>;
  reasons: Record<string, string>;
  scope_mismatch: string[];
  ga_coverage: string[];
  tp_coverage: string[];
}
export interface Entry {
  case: Ticket;
  issues: Issue[];
  evaluation: Evaluation;
  owner: string;
  version: string;
  checked: string;
  as_of: string;
  sources: Record<string, string[]>;
  comments: {
    content: string;
    visibility: Vis;
    author: string;
    date: string;
    role: string;
  }[];
}
export interface Release {
  ga_date: string | null;
  status: string;
  default: boolean;
}
export interface Me {
  user: {
    sub: string;
    owner: string;
    name: string;
    team: string;
    lead: boolean;
    support_access?: boolean;
  };
  demo: boolean;
  public_enabled: boolean;
  versions: Record<string, Record<string, Release>>;
  target: string | null;
}
export interface Audit {
  id: number;
  at: string;
  action: string;
  operation: string;
  user_id: string;
  case_id: string;
  draft_hash: string;
  before_state: Record<string, unknown>;
  after_state: Record<string, unknown>;
}
