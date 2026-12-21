// @vitest-environment jsdom
import React from "react";
import { afterEach, beforeAll, expect, test, vi } from "vitest";
import {
  cleanup,
  render,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Watchlist from "../src/Watchlist";
import Review from "../src/Review";
import type { Entry, Me } from "../src/types";
import { api } from "../src/api";
vi.mock("../src/api", () => ({ api: vi.fn() }));
beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});
const entry: Entry = {
  case: {
    caseNumber: "DEMO-005",
    summary: "Search service integration",
    description: "External provider scope",
    status: "Waiting on Engineering",
    product: "DemoSuite",
    accountName: "Example tenant D",
    accountNumberRef: "123",
    severity: "1",
    sbrGroups: ["Services"],
    lastModifiedDate: "2022-12-14",
  },
  issues: [
    {
      key: "DEMOREQ-105",
      summary: "[TP] Reranker",
      status: "In Progress",
      resolution: "Unresolved",
      fixVersions: [],
      labels: ["1.4-candidate"],
      components: [],
      description: "",
    },
  ],
  evaluation: {
    verdict: "STILL_WAITING",
    target: "DemoSuite 1.4",
    statuses: { "DEMOREQ-105": "CANDIDATE" },
    reasons: {
      "DEMOREQ-105": "Candidate label only; delivery is not confirmed.",
    },
    scope_mismatch: [
      "embedding model support not covered (companion RFE required)",
      "external-provider / model egress not covered (needs external-egress issue)",
    ],
    ga_coverage: [],
    tp_coverage: [],
  },
  owner: "demo-engineer",
  version: "1.4",
  checked: "2022-12-17",
  as_of: "2022-12-17",
  sources: { "DEMOREQ-105": ["comment:0:PRIVATE"] },
  comments: [
    {
      content: "Track DEMOREQ-105",
      visibility: "PRIVATE",
      author: "Demo Engineer",
      date: "2022-12-14",
      role: "Engineer",
    },
  ],
};
const me: Me = {
  user: {
    sub: "m",
    owner: "demo-engineer",
    name: "Demo Engineer",
    team: "Support",
    lead: false,
  },
  demo: true,
  public_enabled: false,
  versions: {
    DemoSuite: {
      "1.4": { ga_date: "2022-11-18", status: "GA", default: true },
    },
  },
  target: null,
};
test("candidate never renders as shipped GA; expand, search and select for review", async () => {
  const u = userEvent.setup(),
    draft = vi.fn();
  render(
    <Watchlist
      rows={[entry]}
      me={me}
      target=""
      setTarget={() => {}}
      onDraft={draft}
      busy={false}
    />,
  );
  const table = screen.getByRole("table");
  expect(within(table).getByText("Candidate")).toBeTruthy();
  expect(table.textContent).not.toMatch(/Fixed · GA/);
  await u.click(screen.getByRole("button", { name: "Expand case DEMO-005" }));
  expect(
    screen.getByText(
      "embedding model support not covered (companion RFE required)",
    ),
  ).toBeTruthy();
  expect(
    screen.getByText(/external-provider \/ model egress not covered/),
  ).toBeTruthy();
  expect(screen.getByText("[TP] Reranker")).toBeTruthy();
  expect(table.textContent).not.toMatch(/Fixed · GA/);
  await u.type(
    screen.getByRole("textbox", { name: "Search cases" }),
    "unmatched",
  );
  expect(screen.getByText("No matching cases")).toBeTruthy();
  await u.clear(screen.getByRole("textbox", { name: "Search cases" }));
  await u.click(screen.getByRole("checkbox", { name: "Select case DEMO-005" }));
  await u.click(screen.getByRole("button", { name: "Review selected" }));
  expect(draft).toHaveBeenCalledWith([entry]);
});
test("preview is non-posting and confirmation is disabled until acknowledged", async () => {
  const u = userEvent.setup(),
    onPost = vi.fn();
  vi.mocked(api)
    .mockResolvedValueOnce({
      text: "Hello,\n\nNo fix confirmed.",
      body: "No fix confirmed.",
      openers: ["Hello,"],
      closers: ["Thank you."],
      evaluation: entry.evaluation,
    })
    .mockResolvedValueOnce({
      text: "Edited private note",
      preview_hash: "single-use",
      draft_hash: "abc123",
      visibility: "PRIVATE",
      target: "DemoSuite 1.4",
    })
    .mockResolvedValueOnce({ posted: true });
  render(<Review items={[entry]} me={me} close={() => {}} posted={onPost} />);
  const edit = await screen.findByRole("textbox");
  await u.clear(edit);
  await u.type(edit, "Edited private note");
  expect(
    (screen.getByRole("button", { name: "Public update" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
  await u.click(screen.getByRole("button", { name: "Preview comment" }));
  const post = await screen.findByRole("button", {
    name: "Confirm & post note",
  });
  expect((post as HTMLButtonElement).disabled).toBe(true);
  expect(vi.mocked(api).mock.calls.every(([p]) => !p.endsWith("/update"))).toBe(
    true,
  );
  await u.click(screen.getByRole("checkbox"));
  await u.click(post);
  await waitFor(() =>
    expect(onPost).toHaveBeenCalledWith("DEMO-005", "PRIVATE"),
  );
  expect(api).toHaveBeenLastCalledWith("/cases/DEMO-005/update", {
    version: "1.4",
    visibility: "PRIVATE",
    text: "Edited private note",
    preview_hash: "single-use",
    confirmed: true,
  });
});

test("engineering triage separates a customer escalation from Jira priority", async () => {
  const { default: Triage } = await import("../src/Triage");
  vi.mocked(api).mockResolvedValueOnce([
    {
      case_id: "DEMO-008",
      case_status: "Waiting on Engineering",
      severity: "3",
      escalation: "ESCALATED",
      impact: "DEGRADED",
      target: "DemoPlatform 2.2",
      last_modified: "2022-12-15",
      verdict: "STILL_WAITING",
      missing_issue_count: 0,
      issues: [
        {
          key: "DEMOPLAT-108",
          work_type: "Backport",
          status: "In Progress",
          priority: "Medium",
          fix_versions: [],
        },
      ],
    },
  ]);
  render(<Triage />);
  const u = userEvent.setup();
  await screen.findByText("DEMO-008");
  const table = screen.getByRole("table");
  expect(within(table).getByText("Escalated")).toBeTruthy();
  expect(table.textContent).toContain("Jira priority: Medium");
  expect(table.textContent).toContain("Backport");
  expect(table.textContent).toContain("Still waiting");
  await u.selectOptions(
    screen.getByRole("combobox", { name: "Escalation" }),
    "NOT_ESCALATED",
  );
  expect(screen.queryByText("DEMO-008")).toBeNull();
  expect(screen.queryByRole("button", { name: /post|draft/i })).toBeNull();
});
