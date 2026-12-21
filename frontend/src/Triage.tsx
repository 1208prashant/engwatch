import React, { useEffect, useState } from "react";
import { ClipboardList, RefreshCw, ShieldCheck } from "lucide-react";
import { api } from "./api";
import { date, ErrorBar, VerdictChip } from "./shared";
import type { Verdict } from "./types";
export type Escalation = "ESCALATED" | "NOT_ESCALATED" | "UNKNOWN";
export type Impact =
  "PRODUCTION_BLOCKED" | "DEGRADED" | "WORKAROUND_AVAILABLE" | "UNKNOWN";
export const escalationLabel: Record<Escalation, string> = {
  ESCALATED: "Escalated",
  NOT_ESCALATED: "Not escalated",
  UNKNOWN: "Not reported",
};
export const impactLabel: Record<Impact, string> = {
  PRODUCTION_BLOCKED: "Production blocked",
  DEGRADED: "Service degraded",
  WORKAROUND_AVAILABLE: "Workaround available",
  UNKNOWN: "Not reported",
};
interface Row {
  case_id: string;
  case_status: string;
  severity: string;
  escalation: Escalation;
  impact: Impact;
  target: string;
  verdict: Verdict;
  last_modified: string;
  issues: {
    key: string;
    work_type: string;
    status: string;
    priority: string | null;
    fix_versions: string[];
  }[];
  missing_issue_count: number;
}
export default function Triage() {
  const [rows, setRows] = useState<Row[]>([]),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(true),
    [cycle, refresh] = useState(0),
    [filter, select] = useState("ALL");
  useEffect(() => {
    let active = true;
    setBusy(true);
    setError("");
    api<Row[]>("/engineering/triage?refresh=" + String(cycle > 0))
      .then((r) => {
        if (active) setRows(r);
      })
      .catch((e) => {
        if (active) {
          setRows([]);
          setError(e.message);
        }
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, [cycle]);
  const shown = rows.filter((r) => filter === "ALL" || r.escalation === filter);
  return (
    <section className="queue triage" aria-label="Engineering triage queue">
      <div className="queuehead">
        <div className="queueheading">
          <span className="tile">
            <ClipboardList size={17} />
          </span>
          <h2>Cases for engineering review</h2>
          <span className="count">{shown.length}</span>
        </div>
        <button
          className="btn"
          disabled={busy}
          onClick={() => refresh(cycle + 1)}
        >
          <RefreshCw size={14} />
          {busy ? "Checking…" : "Refresh triage"}
        </button>
      </div>
      <div className="toolbar">
        <label className="releasecontrol">
          Escalation{" "}
          <select value={filter} onChange={(e) => select(e.target.value)}>
            <option value="ALL">All cases</option>
            {Object.entries(escalationLabel).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <span className="muted">Escalated cases appear first.</span>
      </div>
      {error && <ErrorBar msg={error} />}
      <div className="tablescroll" aria-busy={busy}>
        <table className="secondary">
          <thead>
            <tr>
              <th>Case / status</th>
              <th>Customer escalation / impact</th>
              <th>Jira work / priority</th>
              <th>Target / delivery</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.case_id}>
                <td>
                  <b>{r.case_id}</b>
                  <small>
                    {r.case_status} · S{r.severity}
                  </small>
                  <small>Case updated {date(r.last_modified, true)}</small>
                </td>
                <td>
                  <b className={r.escalation === "ESCALATED" ? "urgent" : ""}>
                    {escalationLabel[r.escalation]}
                  </b>
                  <small>Impact: {impactLabel[r.impact]}</small>
                </td>
                <td>
                  {r.issues.map((i) => (
                    <div key={i.key} className="triage-work">
                      <b>{i.key}</b> · {i.work_type}
                      <small>
                        {i.status} · Jira priority: {i.priority || "Not set"}
                      </small>
                      <small>
                        Fix versions:{" "}
                        {i.fix_versions.join(", ") || "None recorded"}
                      </small>
                    </div>
                  ))}
                  {!r.issues.length && "No verified linked work"}
                  {r.missing_issue_count > 0 && (
                    <small>
                      {r.missing_issue_count} linked issue(s) unavailable
                    </small>
                  )}
                </td>
                <td>
                  <b>{r.target}</b>
                  <small>
                    <VerdictChip value={r.verdict} />
                  </small>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!shown.length && !error && (
        <p className="empty">
          {busy
            ? "Checking authorized cases…"
            : "No matching cases in your authorized queue."}
        </p>
      )}
      <div className="note">
        <ShieldCheck size={17} />
        Read-only triage. Engineering decides fix and backport priority in Jira.
        Escalation does not change issue priority or promise a release.
      </div>
    </section>
  );
}
