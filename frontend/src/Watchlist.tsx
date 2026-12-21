import React, { Fragment, useState } from "react";
import {
  useReactTable,
  getCoreRowModel,
  flexRender,
  createColumnHelper,
} from "@tanstack/react-table";
import {
  ArrowDownWideNarrow,
  ArrowRight,
  Check,
  ChevronDown,
  ChevronRight,
  GitPullRequest,
  Layers3,
  MessageSquare,
  PenLine,
  Search,
  ShieldAlert,
  SlidersHorizontal,
  Target,
  X,
} from "lucide-react";
import { escalationLabel, impactLabel } from "./Triage";
import type { Entry, Me, Verdict } from "./types";
import {
  date,
  FixChip,
  icons,
  order,
  VerdictChip,
  verdictNames,
} from "./shared";
function Details({ r }: { r: Entry }) {
  return (
    <div className="detail">
      <div className="detailtop">
        <div>
          <span className="eyebrow">CASE EVIDENCE</span>
          <h3>Engineering assessment</h3>
        </div>
        <span className="tag">{r.evaluation.target}</span>
      </div>
      <p className="muted">Customer ask: {r.case.description}</p>
      <p className="muted">
        Customer escalation: {escalationLabel[r.case.escalation || "UNKNOWN"]} ·
        Impact: {impactLabel[r.case.customerImpact || "UNKNOWN"]}
      </p>
      <div className="evidencegrid">
        <section>
          <h4>
            <GitPullRequest size={15} /> Linked engineering work
          </h4>
          {r.issues.map((i) => (
            <div className="issuebox" key={i.key}>
              <div className="between">
                <b className="key">{i.key}</b>
                <FixChip value={r.evaluation.statuses[i.key]} />
              </div>
              <strong>{i.summary}</strong>
              <p>
                {i.status} / {i.resolution || "Unresolved"} · Fix versions:{" "}
                {i.fixVersions.join(", ") || "None"}
              </p>
              {i.labels.length > 0 && (
                <small>Labels: {i.labels.join(", ")}</small>
              )}
              <p>{r.evaluation.reasons[i.key]}</p>
              <small>Source: {r.sources[i.key]?.join(" · ")}</small>
            </div>
          ))}
          {!r.issues.length && <p>No resolved issue evidence.</p>}
        </section>
        <section>
          <h4>
            <ShieldAlert size={15} /> Scope assessment
          </h4>
          {r.evaluation.scope_mismatch.length ? (
            <ul className="gaps">
              {r.evaluation.scope_mismatch.map((m) => (
                <li key={m}>{m}</li>
              ))}
            </ul>
          ) : (
            <div className="covered">
              <Check size={16} /> All requested capabilities covered at GA.
            </div>
          )}
          <h4 className="timelinetitle">
            <MessageSquare size={15} /> Case timeline
          </h4>
          <div className="timeline">
            {[...r.comments]
              .sort((a, b) => b.date.localeCompare(a.date))
              .map((c, i) => (
                <article key={i}>
                  <div>
                    <b>{c.author}</b>{" "}
                    <span className="mini">{c.visibility}</span>
                  </div>
                  <small>
                    {date(c.date, true)} · {c.role}
                  </small>
                  <p>{c.content}</p>
                </article>
              ))}
          </div>
        </section>
      </div>
    </div>
  );
}
const h = createColumnHelper<Entry>();
export default function Watchlist({
  rows,
  me,
  target,
  setTarget,
  onDraft,
  busy,
}: {
  rows: Entry[];
  me: Me;
  target: string;
  setTarget: (s: string) => void;
  onDraft: (a: Entry[]) => void;
  busy: boolean;
}) {
  const [query, q] = useState(""),
    [filters, showFilters] = useState(false),
    [product, prod] = useState(""),
    [group, grp] = useState(""),
    [account, acct] = useState(""),
    [owner, own] = useState(""),
    [team, tm] = useState(""),
    [verdict, ver] = useState<Verdict | "">(""),
    [sort, sortBy] = useState("ready"),
    [expanded, expand] = useState<Record<string, boolean>>({}),
    [selected, select] = useState<Record<string, boolean>>({});
  const filterCount = [product, group, account, owner, team].filter(
    Boolean,
  ).length;
  const base = rows.filter(
    (r) =>
      (!product || r.case.product === product) &&
      (!group || r.case.sbrGroups.includes(group)) &&
      (!account || r.case.accountNumberRef === account) &&
      (!owner || r.owner === owner) &&
      (!team || me.user.team === team),
  );
  const shown = base
    .filter(
      (r) =>
        (!verdict || r.evaluation.verdict === verdict) &&
        [
          r.case.caseNumber,
          r.case.summary,
          r.case.accountName,
          r.case.accountNumberRef,
          ...Object.keys(r.sources),
        ]
          .join(" ")
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    )
    .sort((a, b) =>
      sort === "ready"
        ? order.indexOf(a.evaluation.verdict) -
            order.indexOf(b.evaluation.verdict) ||
          b.case.lastModifiedDate.localeCompare(a.case.lastModifiedDate)
        : sort === "sev"
          ? a.case.severity.localeCompare(b.case.severity)
          : b.case.lastModifiedDate.localeCompare(a.case.lastModifiedDate),
    );
  const selectedRows = shown.filter((r) => selected[r.case.caseNumber]);
  const all = !!shown.length && selectedRows.length === shown.length;
  const columns = [
    h.display({
      id: "select",
      header: () => (
        <input
          type="checkbox"
          aria-label="Select all visible cases"
          checked={all}
          ref={(el) => {
            if (el) el.indeterminate = selectedRows.length > 0 && !all;
          }}
          onChange={() =>
            select(
              Object.fromEntries(shown.map((r) => [r.case.caseNumber, !all])),
            )
          }
        />
      ),
      cell: ({ row: { original: r } }) => (
        <input
          type="checkbox"
          aria-label={"Select case " + r.case.caseNumber}
          checked={!!selected[r.case.caseNumber]}
          onChange={(e) =>
            select({ ...selected, [r.case.caseNumber]: e.target.checked })
          }
        />
      ),
    }),
    h.display({
      id: "case",
      header: "Case / account",
      cell: ({ row: { original: r } }) => (
        <div className="casecell">
          <div className="caseidline">
            <button
              aria-label={"Expand case " + r.case.caseNumber}
              aria-expanded={!!expanded[r.case.caseNumber]}
              onClick={() =>
                expand({
                  ...expanded,
                  [r.case.caseNumber]: !expanded[r.case.caseNumber],
                })
              }
              className="caselink"
            >
              {expanded[r.case.caseNumber] ? (
                <ChevronDown size={13} />
              ) : (
                <ChevronRight size={13} />
              )}
              #{r.case.caseNumber}
            </button>
            <span className={"sev s" + r.case.severity}>
              S{r.case.severity}
            </span>
          </div>
          <strong>{r.case.summary}</strong>
          <small>{r.case.accountName || r.case.accountNumberRef}</small>
        </div>
      ),
    }),
    h.display({
      id: "issue",
      header: "Linked work",
      cell: ({ row: { original: r } }) =>
        r.issues[0] ? (
          <>
            <div className="issueline">
              {r.issues[0].key}
              {r.issues.length > 1 && (
                <span className="extra">+{r.issues.length - 1}</span>
              )}
            </div>
            <FixChip value={r.evaluation.statuses[r.issues[0].key]} />
          </>
        ) : (
          <span className="muted">No verified issue</span>
        ),
    }),
    h.display({
      id: "target",
      header: "Target",
      cell: ({ row: { original: r } }) => (
        <span className="targetcell">
          {r.case.product}
          <b>{r.version}</b>
        </span>
      ),
    }),
    h.display({
      id: "verdict",
      header: "Verdict",
      cell: ({ row: { original: r } }) => (
        <VerdictChip value={r.evaluation.verdict} />
      ),
    }),
    h.display({
      id: "updated",
      header: "Updated",
      cell: ({ row: { original: r } }) => (
        <span className="updated" title={r.case.lastModifiedDate}>
          {date(r.case.lastModifiedDate)}
        </span>
      ),
    }),
    h.display({
      id: "action",
      header: "Action",
      cell: ({ row: { original: r } }) => (
        <button
          title="Draft update"
          aria-label={"Draft update for case " + r.case.caseNumber}
          className="draftbtn"
          onClick={() => onDraft([r])}
        >
          <PenLine size={15} />
          <span>Draft</span>
        </button>
      ),
    }),
  ];
  const table = useReactTable({
    autoResetPageIndex: false,
    data: shown,
    columns,
    getCoreRowModel: getCoreRowModel(),
    getRowId: (r) => r.case.caseNumber,
  });
  function clear() {
    prod("");
    grp("");
    acct("");
    own("");
    tm("");
    ver("");
    q("");
    select({});
    if (target) setTarget("");
  }
  const options = (xs: string[]) =>
    Array.from(new Set(xs))
      .filter(Boolean)
      .sort()
      .map((x) => <option key={x}>{x}</option>);
  return (
    <>
      <div className="kpis">
        {order.map((v, i) => {
          const Icon = icons[v],
            count = base.filter((r) => r.evaluation.verdict === v).length;
          return (
            <button
              aria-pressed={verdict === v}
              key={v}
              onClick={() => ver(verdict === v ? "" : v)}
              className={"kpi " + v + (verdict === v ? " active" : "")}
            >
              <div className="klabel">
                <span className="kicon">
                  <Icon size={18} />
                </span>
                {verdictNames[v]}
                <ChevronRight className="kchev" size={15} />
              </div>
              <div className="metric">
                <b>{String(count).padStart(2, "0")}</b>
                <span>
                  {
                    [
                      "Verified GA coverage",
                      "Delivered with gaps",
                      "No verified delivery",
                    ][i]
                  }
                </span>
              </div>
              <div className="meter">
                {Array.from({ length: 32 }, (_, j) => (
                  <i
                    key={j}
                    className={
                      j < Math.round((count / (base.length || 1)) * 32)
                        ? "lit"
                        : ""
                    }
                  />
                ))}
              </div>
            </button>
          );
        })}
      </div>
      <section className="queue" aria-label="Case queue">
        <div className="queuehead">
          <div className="queueheading">
            <span className="tile">
              <Layers3 size={17} />
            </span>
            <h2>Case queue</h2>
            <span className="count">{shown.length}</span>
          </div>
          <label className="sort">
            <ArrowDownWideNarrow size={15} />
            <select
              aria-label="Sort queue"
              value={sort}
              onChange={(e) => sortBy(e.target.value)}
            >
              <option value="ready">Readiness first</option>
              <option value="recent">Recently updated</option>
              <option value="sev">Highest severity</option>
            </select>
          </label>
        </div>
        <div className="toolbar">
          <div className="search">
            <Search size={16} />
            <input
              aria-label="Search cases"
              placeholder="Search cases, accounts, or issues…"
              value={query}
              onChange={(e) => q(e.target.value)}
            />
            {query && (
              <button
                className="iconbtn"
                aria-label="Clear search"
                onClick={() => q("")}
              >
                <X size={13} />
              </button>
            )}
          </div>
          <div className="releasecontrol">
            <Target size={15} />
            <select
              aria-label="Target release"
              value={target}
              onChange={(e) => setTarget(e.target.value)}
            >
              <option value="">All target releases</option>
              {Object.entries(me.versions).flatMap(([p, vs]) =>
                Object.keys(vs).map((v) => (
                  <option key={p + v}>
                    {p} {v}
                  </option>
                )),
              )}
            </select>
          </div>
          <button
            aria-expanded={filters}
            className={"btn filters " + (filters ? "sel" : "")}
            onClick={() => showFilters(!filters)}
          >
            <SlidersHorizontal size={15} />
            Filters{filterCount > 0 && <b>{filterCount}</b>}
          </button>
        </div>
        {filters && (
          <div className="filtertray">
            {[
              [
                "Product",
                product,
                prod,
                options(rows.map((r) => r.case.product)),
              ],
              [
                "SBR group",
                group,
                grp,
                options(rows.flatMap((r) => r.case.sbrGroups)),
              ],
              [
                "Account",
                account,
                acct,
                Array.from(
                  new Map(
                    rows.map((r) => [
                      r.case.accountNumberRef,
                      r.case.accountName || r.case.accountNumberRef,
                    ]),
                  ),
                ).map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                )),
              ],
              ["Owner", owner, own, options(rows.map((r) => r.owner))],
              ["Team", team, tm, options([me.user.team])],
            ].map((tuple, i) => {
              const [name, v, fn, opts] = tuple as [
                string,
                string,
                (x: string) => void,
                React.ReactNode,
              ];
              return (
                <label key={i}>
                  {name}
                  <select value={v} onChange={(e) => fn(e.target.value)}>
                    <option value="">All</option>
                    {opts}
                  </select>
                </label>
              );
            })}
            <button className="textbtn" onClick={clear}>
              Reset
            </button>
          </div>
        )}
        {verdict && (
          <div className="activefilter">
            Showing {verdictNames[verdict].toLowerCase()}{" "}
            <button
              aria-label="Clear verdict filter"
              className="iconbtn"
              onClick={() => ver("")}
            >
              <X size={13} />
            </button>
          </div>
        )}
        {selectedRows.length > 0 && (
          <div className="selection">
            <b>{selectedRows.length} selected</b>
            <button className="btn" onClick={() => onDraft(selectedRows)}>
              Review selected <ArrowRight size={14} />
            </button>
            <button className="textbtn" onClick={() => select({})}>
              Clear
            </button>
          </div>
        )}
        <div className="tablescroll" aria-busy={busy}>
          <table className="cases">
            <thead>
              {table.getHeaderGroups().map((g) => (
                <tr key={g.id}>
                  {g.headers.map((c) => (
                    <th key={c.id}>
                      {flexRender(c.column.columnDef.header, c.getContext())}
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
            <tbody>
              {table.getRowModel().rows.map((row) => (
                <Fragment key={row.id}>
                  <tr
                    className={
                      expanded[row.id]
                        ? "expanded"
                        : selected[row.id]
                          ? "picked"
                          : ""
                    }
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id}>
                        {flexRender(
                          cell.column.columnDef.cell,
                          cell.getContext(),
                        )}
                      </td>
                    ))}
                  </tr>
                  {expanded[row.id] && (
                    <tr>
                      <td colSpan={7} className="detailcell">
                        <Details r={row.original} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
        {!shown.length && (
          <div className="empty">
            <Search size={25} />
            <h3>{busy ? "Loading your watchlist…" : "No matching cases"}</h3>
            <p>Try another search or target release.</p>
            <button className="btn" onClick={clear}>
              Reset filters
            </button>
          </div>
        )}
        <div className="queuefoot">
          <span>
            {shown.length} {shown.length === 1 ? "case" : "cases"} in view
          </span>
          <span>
            <span className="dot" />{" "}
            {me.user.lead ? "Team scope" : "Assigned to you"}
          </span>
        </div>
      </section>
    </>
  );
}
