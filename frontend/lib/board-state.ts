import { money, type DemoInvitation, type SavingsRun } from "./contracts";

export function boardState(run: SavingsRun | null, invitation: DemoInvitation | null) {
  if (invitation) {
    const messages = {
      pending: ["Invitation Queued", "The transaction list is queued for the linked phone."],
      sending: ["Sending Transactions", "Photon is sending the demo ledger."],
      accepted: ["Awaiting Your Reply", "Photon accepted the transaction list. Reply “save me money” on your phone or start here."],
      paused: ["Invitation Paused", "Photon paused the invitation. You can still start the scan here."],
    };
    const [title, detail] = messages[invitation];
    return { title, detail, location: "Your Home" };
  }
  if (!run) return { title: "Ready To Start", detail: "Start a savings scan to check recurring charges and compare offers.", location: "Your Home" };
  if (run.finished_at) {
    const found = (run.savings_cents ?? 0) > 0;
    return { title: found ? "Savings Found" : "Scan Complete", location: "Opportunity Hub",
      detail: found ? `${money(run.savings_cents!)} in potential annual plan savings. Select Opportunity Hub to see the evidence.` : "The scan found no lower-priced qualifying plan." };
  }
  const step = run.steps.find(s => s.sponsor !== "TraceRoot" && (s.status === "running" || s.status === "retry"));
  const location = step?.sponsor === "Notte" ? "Utility Center" : "Bills";
  if (step?.status === "retry") return { title: "Awaiting Retry", detail: step.detail, location };
  if (step) return { title: step.sponsor === "Notte" ? "Comparing Offers" : "Checking Transactions", detail: step.detail, location };
  return { title: "Scan Queued", detail: "Your savings request is in the worker queue.", location: "Your Home" };
}
