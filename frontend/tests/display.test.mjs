import { test } from "node:test";
import assert from "node:assert/strict";
import { fixLabel } from "../src/presentation.mjs";
test("only verified GA status has a GA fix chip", () => {
  for (const status of [
    "CANDIDATE",
    "FIXED_TP",
    "NOT_FIXED",
    "UNKNOWN",
    "3.6-candidate",
    "[TP]",
    "Done",
    null,
  ])
    assert.doesNotMatch(fixLabel(status), /\bGA\b/);
  assert.equal(fixLabel("FIXED_GA"), "Fixed · GA");
  assert.equal(fixLabel("CANDIDATE"), "Candidate");
  assert.match(fixLabel("FIXED_TP"), /Tech Preview/);
});
