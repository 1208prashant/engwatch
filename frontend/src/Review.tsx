import { useEffect, useState } from "react";
import { Button } from "@patternfly/react-core/dist/esm/components/Button";
import {
  ArrowRight,
  Check,
  LockKeyhole,
  Globe,
  ShieldCheck,
} from "lucide-react";
import { api } from "./api";
import type { Entry, Me, Vis, Evaluation } from "./types";
import { Modal, ErrorBar, VerdictChip } from "./shared";
interface Draft {
  text: string;
  body: string;
  openers: string[];
  closers: string[];
  evaluation: Evaluation;
}
interface Preview {
  text: string;
  draft_hash: string;
  preview_hash: string;
  target: string;
  visibility: Vis;
}
export default function Review({
  items,
  me,
  close,
  posted,
}: {
  items: Entry[];
  me: Me;
  close: () => void;
  posted: (n: string, v: Vis) => void;
}) {
  const [idx, index] = useState(0),
    [vis, visibility] = useState<Vis>("PRIVATE"),
    [draft, setDraft] = useState<Draft>(),
    [text, edit] = useState(""),
    [op, open] = useState(""),
    [cl, end] = useState(""),
    [preview, review] = useState<Preview>(),
    [confirm, check] = useState(false),
    [error, err] = useState(""),
    [busy, working] = useState(false),
    [retry, reload] = useState(0);
  const entry = items[idx],
    n = entry.case.caseNumber,
    base = `/cases/${n}`;
  useEffect(() => {
    let current = true;
    setDraft(undefined);
    review(undefined);
    check(false);
    err("");
    api<Draft>(base + "/draft", { version: entry.version, visibility: vis })
      .then((d) => {
        if (current) {
          setDraft(d);
          edit(d.text);
          open(d.openers[0]);
          end(d.closers[0]);
        }
      })
      .catch((e) => {
        if (current) err(e.message);
      });
    return () => {
      current = false;
    };
  }, [n, vis, retry]);
  const content =
    vis === "PRIVATE"
      ? text
      : [op, draft?.body, cl].filter(Boolean).join("\n\n");
  async function next() {
    if (!draft || busy) return;
    working(true);
    err("");
    try {
      if (!preview) {
        review(
          await api<Preview>(base + "/draft", {
            version: entry.version,
            visibility: vis,
            text: content,
          }),
        );
        check(false);
      } else {
        await api(base + "/update", {
          version: entry.version,
          visibility: vis,
          text: preview.text,
          preview_hash: preview.preview_hash,
          confirmed: confirm,
        });
        posted(n, vis);
        if (idx + 1 === items.length) {
          close();
        } else {
          setDraft(undefined);
          review(undefined);
          check(false);
          visibility("PRIVATE");
          index(idx + 1);
        }
      }
    } catch (e) {
      err((e as Error).message);
      review(undefined);
      check(false);
    } finally {
      working(false);
    }
  }
  return (
    <Modal
      title={preview ? "Confirm reviewed update" : "Draft case update"}
      close={close}
      locked={busy}
    >
      <div className="modalbody">
        <div className="reviewcontext">
          <b>#{n}</b>
          <span>{entry.case.summary}</span>
        </div>
        <div className="stepbar">
          <span className={!preview ? "on" : ""}>01 &nbsp; Compose</span>
          <ArrowRight size={13} />
          <span className={preview ? "on" : ""}>02 &nbsp; Confirm preview</span>
          <small>
            {idx + 1} of {items.length}
          </small>
        </div>
        {error && <ErrorBar msg={error} />}
        <label className="formlabel">Comment visibility</label>
        <div className="visoptions">
          {(["PRIVATE", "PUBLIC"] as Vis[]).map((v) => (
            <button
              key={v}
              aria-pressed={vis === v}
              className={vis === v ? "chosen" : ""}
              disabled={
                !!preview || busy || (v === "PUBLIC" && !me.public_enabled)
              }
              onClick={() => visibility(v)}
            >
              {v === "PRIVATE" ? (
                <LockKeyhole size={15} />
              ) : (
                <Globe size={15} />
              )}{" "}
              {v === "PRIVATE" ? "Private note" : "Public update"}
            </button>
          ))}
        </div>
        <p className="muted small">
          {vis === "PRIVATE"
            ? "Internal only. The customer will not see this note."
            : "Customer-visible. Only approved wording can be posted."}
          {!me.public_enabled ? " Public posting is disabled." : ""}
        </p>
        {draft && (
          <>
            <div className="between">
              <label className="formlabel" htmlFor="draft-text">
                {preview ? "Exact comment to post" : "Comment draft"}
              </label>
              <VerdictChip value={draft.evaluation.verdict} />
            </div>
            {preview ? (
              <>
                <div className="finaltext">{preview.text}</div>
                <div className="hash">
                  SHA-256 · {preview.draft_hash.slice(0, 20)}…
                </div>
                <label className="confirm">
                  <input
                    type="checkbox"
                    checked={confirm}
                    onChange={(e) => check(e.target.checked)}
                  />
                  I reviewed the exact text and {vis.toLowerCase()} visibility
                  for case #{n}.
                </label>
              </>
            ) : vis === "PRIVATE" ? (
              <textarea
                id="draft-text"
                value={text}
                onChange={(e) => edit(e.target.value)}
                maxLength={8000}
                rows={8}
              />
            ) : (
              <>
                <div className="twocol">
                  {[
                    [op, open, draft.openers, "Greeting"],
                    [cl, end, draft.closers, "Closing"],
                  ].map((tuple, idx) => {
                    const [v, fn, arr, title] = tuple as [
                      string,
                      (s: string) => void,
                      string[],
                      string,
                    ];
                    return (
                      <label key={idx}>
                        {title}
                        <select value={v} onChange={(e) => fn(e.target.value)}>
                          <option value="">None</option>
                          {arr.map((x) => (
                            <option key={x}>{x}</option>
                          ))}
                        </select>
                      </label>
                    );
                  })}
                </div>
                <div className="finaltext">{content}</div>
              </>
            )}
          </>
        )}
        {!draft && !error && <p role="status">Loading verified assessment…</p>}
        {!draft && error && (
          <button onClick={() => reload(retry + 1)}>Reload draft</button>
        )}
        <div className="safety">
          <ShieldCheck size={15} /> Case status will not change. Each post is
          audited.
        </div>
      </div>
      <footer className="modalfooter">
        <button
          className="btn"
          disabled={busy}
          onClick={() =>
            preview ? (review(undefined), check(false)) : close()
          }
        >
          {preview ? "Back to edit" : "Cancel"}
        </button>
        <Button
          variant="primary"
          className="primary pfaction"
          onClick={next}
          isDisabled={
            busy || !draft || !content?.trim() || (!!preview && !confirm)
          }
        >
          {busy ? (
            "Working…"
          ) : preview ? (
            <>
              <Check size={16} /> Confirm & post{" "}
              {vis === "PRIVATE" ? "note" : "update"}
            </>
          ) : (
            <>
              Preview comment <ArrowRight size={16} />
            </>
          )}
        </Button>
      </footer>
    </Modal>
  );
}
