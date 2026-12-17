// Presentation never infers GA from a release or Jira workflow status.
export function fixLabel(status) {
  return (
    {
      FIXED_GA: "Fixed · GA",
      FIXED_TP: "Fixed · Tech Preview",
      CANDIDATE: "Candidate",
      NOT_FIXED: "Not fixed",
      UNKNOWN: "Unverified",
    }[status] ?? "Unverified"
  );
}
export const verdictNames = {
  READY_TO_UPDATE: "Ready to update",
  PARTIAL: "Partial coverage",
  STILL_WAITING: "Still waiting",
};
