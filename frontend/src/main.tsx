import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Boxes,
  Check,
  ChevronRight,
  ClipboardCheck,
  ClipboardList,
  Clock3,
  History,
  Layers3,
  LockKeyhole,
  Menu,
  PanelLeft,
  RefreshCw,
  ShieldCheck,
  X,
} from "lucide-react";
import { api, signIn } from "./api";
import { date, ErrorBar } from "./shared";
import Watchlist from "./Watchlist";
import Review from "./Review";
import Triage from "./Triage";
import type { Entry, Me, Audit, Vis } from "./types";
import "./style.css";
type Page = "Engineering triage" | "Watchlist" | "Release map" | "Audit trail";
const pages: Page[] = [
  "Watchlist",
  "Engineering triage",
  "Release map",
  "Audit trail",
];
const pIcons = [Layers3, ClipboardList, Boxes, History];
const readPage = () =>
  pages.find(
    (p) => p.toLowerCase().replace(" ", "-") === location.hash.slice(1),
  ) || "Watchlist";
function App() {
  const [me, identity] = useState<Me>(),
    [rows, data] = useState<Entry[]>([]),
    [target, release] = useState(""),
    [selectedPage, pick] = useState<Page>(readPage),
    [audit, ledger] = useState<Audit[]>([]),
    [auditBusy, loadingAudit] = useState(false),
    [busy, working] = useState(true),
    [error, err] = useState(""),
    [review, draft] = useState<Entry[]>(),
    [stamp, synced] = useState(""),
    [toast, notify] = useState(""),
    [mobile, menu] = useState(false),
    [ready, boot] = useState(false);
  const triageOnly = me?.user.support_access === false;
  const page: Page = triageOnly ? "Engineering triage" : selectedPage;
  const seq = useRef(0);
  async function load(t: string, fresh = false) {
    const id = ++seq.current;
    working(true);
    err("");
    try {
      const result = await api<Entry[]>(
        "/cases/woe?" +
          new URLSearchParams({
            ...(t ? { target: t } : {}),
            refresh: String(fresh),
          }),
      );
      if (seq.current === id) {
        data(result);
        synced(
          result.length
            ? result.map((r) => r.checked).sort()[0]
            : new Date().toISOString(),
        );
      }
    } catch (e) {
      if (seq.current === id) {
        data([]);
        err((e as Error).message);
      }
    } finally {
      if (seq.current === id) working(false);
    }
  }
  useEffect(() => {
    (async () => {
      try {
        await signIn();
        const m = await api<Me>("/me");
        identity(m);
        release(m.target || "");
        if (
          m.user.support_access !== false &&
          readPage() !== "Engineering triage"
        )
          await load(m.target || "");
        else working(false);
        boot(true);
      } catch (e) {
        err((e as Error).message);
        working(false);
      }
    })();
    const change = () => pick(readPage());
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  async function auditLoad() {
    loadingAudit(true);
    try {
      ledger(await api<Audit[]>("/audit"));
      err("");
    } catch (e) {
      err((e as Error).message);
    } finally {
      loadingAudit(false);
    }
  }
  useEffect(() => {
    if (ready && page === "Audit trail") void auditLoad();
    if (ready && page === "Watchlist" && !stamp) void load(target);
  }, [page, ready]);
  useEffect(() => {
    if (!toast) return;
    const id = window.setTimeout(() => notify(""), 6000);
    return () => clearTimeout(id);
  }, [toast]);
  function go(p: Page) {
    pick(p);
    location.hash = p.toLowerCase().replace(" ", "-");
    menu(false);
    err("");
  }
  async function changeTarget(t: string) {
    release(t);
    data([]);
    void load(t, true);
    try {
      await api("/me/preferences", { target: t || null }, "PUT");
    } catch (e) {
      err((e as Error).message);
    }
  }
  function posted(n: string, v: Vis) {
    notify(
      `${v === "PRIVATE" ? "Private note" : "Public update"} posted to #${n}.`,
    );
    void load(target, true);
  }
  const titles = {
    "Engineering triage": "Engineering triage",
    Watchlist: "Engineering watchlist",
    "Release map": "Release map",
    "Audit trail": "Audit trail",
  };
  const subtitles = {
    "Engineering triage":
      "Review customer escalations alongside linked fixes and backports before setting priorities in Jira.",
    Watchlist:
      "Track engineering delivery and review customer updates in one place.",
    "Release map": "The release evidence used to evaluate your cases.",
    "Audit trail":
      "A read-only history of confirmed case updates in your scope.",
  };
  return (
    <div className="app">
      <a className="skip" href="#main">
        Skip to content
      </a>
      {mobile && (
        <button
          className="scrim"
          aria-label="Close navigation"
          onClick={() => menu(false)}
        />
      )}
      <aside className={mobile ? "sidebar opened" : "sidebar"}>
        <div className="brand">
          <img src="/mark.svg" alt="" />
          <div>
            EngWatch<small>SUPPORT OPERATIONS</small>
          </div>
        </div>
        <div className="sidebody">
          <div className="navcap">WORKSPACE</div>
          {pages.map((p, i) => {
            if (triageOnly && p !== "Engineering triage") return null;
            const Icon = pIcons[i];
            return (
              <React.Fragment key={p}>
                {p === "Audit trail" && (
                  <div className="navcap governance">GOVERNANCE</div>
                )}
                <button
                  onClick={() => go(p)}
                  aria-current={page === p ? "page" : undefined}
                  className={"navitem " + (p === page ? "current" : "")}
                >
                  <Icon size={17} />
                  {p}
                  {p === page && <span className="navlit" />}
                </button>
              </React.Fragment>
            );
          })}
        </div>
        <div className="sidebottom">
          <div className="guard">
            <ShieldCheck size={17} />
            <div>
              Review guard <small>Human confirmation on</small>
            </div>
          </div>
          <div className="profile">
            <span className="avatar">
              {me?.user.name
                .split(" ")
                .map((w) => w[0])
                .slice(0, 2)
                .join("") || "EW"}
            </span>
            <div>
              <b>{me?.user.name || "EngWatch"}</b>
              <small>
                {triageOnly
                  ? "Engineering reviewer"
                  : me?.user.lead
                    ? "Team lead"
                    : "Support engineer"}
              </small>
            </div>
          </div>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="crumbs">
            <button
              className="iconbtn mobilemenu"
              aria-label="Open navigation"
              onClick={() => menu(true)}
            >
              <Menu size={19} />
            </button>
            <PanelLeft className="panelglyph" size={16} />
            <span>Workspace</span>
            <ChevronRight size={13} />
            <b>{page}</b>
          </div>
          <div className="env">
            <i />
            {me?.demo
              ? "Sandbox workspace"
              : me
                ? "Live workspace"
                : "Connecting"}
          </div>
        </header>
        <main id="main">
          <div className="intro">
            <div>
              <div className="eyebrow">
                <span className="rule" />
                {page === "Watchlist"
                  ? "CASE OPERATIONS"
                  : page === "Engineering triage"
                    ? "CUSTOMER ESCALATIONS"
                    : page === "Release map"
                      ? "RELEASE INTELLIGENCE"
                      : "GOVERNANCE"}
              </div>
              <h1>{titles[page]}</h1>
              <p>{subtitles[page]}</p>
            </div>
            {page !== "Release map" && page !== "Engineering triage" && (
              <button
                className="btn refresh"
                disabled={busy || auditBusy}
                onClick={() =>
                  !me
                    ? location.reload()
                    : page === "Audit trail"
                      ? auditLoad()
                      : load(target, true)
                }
              >
                <RefreshCw
                  size={15}
                  className={busy || auditBusy ? "spin" : ""}
                />
                {busy || auditBusy ? "Syncing…" : "Refresh"}
              </button>
            )}
          </div>
          {error && <ErrorBar msg={error} />}{" "}
          {me && page === "Engineering triage" && <Triage />}
          {me && page === "Watchlist" && (
            <Watchlist
              rows={rows}
              me={me}
              target={target}
              setTarget={changeTarget}
              onDraft={draft}
              busy={busy}
            />
          )}
          {me && page === "Release map" && (
            <section className="queue">
              <div className="queuehead">
                <div className="queueheading">
                  <div className="tile">
                    <Boxes size={17} />
                  </div>
                  <h2>Product releases</h2>
                </div>
                <span className="tag">
                  {me.demo ? "Synthetic release data" : "Configured source"}
                </span>
              </div>
              <div className="tablescroll">
                <table className="secondary">
                  <thead>
                    <tr>
                      <th>Product</th>
                      <th>Target version</th>
                      <th>Release state</th>
                      <th>GA date (UTC)</th>
                      <th>Default target</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(me.versions).flatMap(([p, vs]) =>
                      Object.entries(vs).map(([v, r]) => (
                        <tr key={p + v}>
                          <td>
                            <b>{p}</b>
                          </td>
                          <td>{v}</td>
                          <td>
                            <span className="tag">{r.status}</span>
                          </td>
                          <td>{r.ga_date || "Not confirmed"}</td>
                          <td>{r.default ? "Yes" : "—"}</td>
                        </tr>
                      )),
                    )}
                  </tbody>
                </table>
              </div>
              <div className="note">
                <ShieldCheck size={17} /> A release date alone does not confirm
                delivery. Each fix must also match the version, maturity and
                requested scope.
              </div>
            </section>
          )}
          {me && page === "Audit trail" && (
            <section className="queue">
              <div className="queuehead">
                <div className="queueheading">
                  <div className="tile">
                    <History size={17} />
                  </div>
                  <h2>Update history</h2>
                  <span className="count">{audit.length}</span>
                </div>
                <span className="tag">
                  <LockKeyhole size={12} /> Append-only
                </span>
              </div>
              {!audit.length ? (
                <div className="empty auditEmpty">
                  <div className="emptyicon">
                    <ClipboardCheck size={29} />
                  </div>
                  <h3>
                    {auditBusy
                      ? "Checking the ledger…"
                      : "No confirmed updates yet"}
                  </h3>
                  <p>
                    After you review and confirm a draft, its delivery record
                    appears here.
                  </p>
                  <button className="btn" onClick={() => go("Watchlist")}>
                    Open watchlist <ChevronRight size={14} />
                  </button>
                </div>
              ) : (
                <div className="auditlist">
                  {audit.map((a) => (
                    <details key={a.id}>
                      <summary>
                        <span className="tile">
                          <ShieldCheck size={16} />
                        </span>
                        <div>
                          <b>#{a.case_id}</b>
                          <small>
                            {a.user_id} · {date(a.at, true)}
                          </small>
                        </div>
                        <span className="tag">
                          {a.action.replaceAll("_", " ")}
                        </span>
                      </summary>
                      <dl>
                        {Object.entries({
                          Operation: a.operation,
                          "Draft SHA-256": a.draft_hash,
                          Before: JSON.stringify(a.before_state),
                          After: JSON.stringify(a.after_state),
                        }).map(([k, v]) => (
                          <React.Fragment key={k}>
                            <dt>{k}</dt>
                            <dd>{v}</dd>
                          </React.Fragment>
                        ))}
                      </dl>
                    </details>
                  ))}
                </div>
              )}
            </section>
          )}
          {!me && !error && (
            <div className="empty">Connecting to your workspace…</div>
          )}
          <div className="pagefoot">
            <span>
              <ShieldCheck size={13} /> Human-reviewed updates only
            </span>
            {stamp && page === "Watchlist" && (
              <span>
                <Clock3 size={12} /> Last checked {date(stamp, true)}
              </span>
            )}
          </div>
        </main>
      </div>
      {review && me && (
        <Review
          items={review}
          me={me}
          close={() => draft(undefined)}
          posted={posted}
        />
      )}{" "}
      {toast && (
        <div role="status" className="toast">
          <Check size={16} />
          {toast}
          <button
            className="iconbtn"
            aria-label="Dismiss notification"
            onClick={() => notify("")}
          >
            <X size={13} />
          </button>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
