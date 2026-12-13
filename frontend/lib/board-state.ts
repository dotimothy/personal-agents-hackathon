import { money, type DemoInvitation, type SavingsRun } from "./contracts";

export function boardState(run: SavingsRun | null, invitation: DemoInvitation | null, settled = false) {
  if (invitation) {
    const messages = {
      pending: ["Invitation Queued", "The transaction list is queued for the linked phone.", "Your transaction list is queued."],
      sending: ["Sending Transactions", "Photon is sending the demo ledger.", "I’m sending your transactions."],
      accepted: ["Awaiting Your Reply", "Photon accepted the transaction list. Reply “save me money” on your phone or start here.", "Text me “save me money” to begin."],
      paused: ["Invitation Paused", "Photon paused the invitation. You can still start the scan here.", "My message is paused. You can start here."],
      unavailable: ["Invitation Unavailable", "Recoup couldn’t queue the intro for the linked phone. You can start the scan here.", "You can start the demo right here."],
    };
    const [title, detail, speech] = messages[invitation];
    return { title, detail, speech, location: "Your Home" };
  }
  if (!run) return { title: "Ready To Start", speech: "I’m ready to check your bills.", detail: "Start a savings scan to check recurring charges and compare offers.", location: "Your Home" };
  if (run.finished_at) {
    const found = (run.savings_cents ?? 0) > 0;
    if (settled) return { title: "Ready For Your Next Request", location: "Your Home",
      speech: found ? "Your offer is at Opportunity Hub. What’s next?" : "I’m ready for your next request.",
      detail: "The scan is complete. You can review its findings in Run Details." };
    return { title: found ? "Savings Found" : "Scan Complete", location: "Opportunity Hub",
      speech: found ? `I found a plan that could save you ${money(run.savings_cents!)}/year.` : "I finished checking the offers.",
      detail: found ? `${money(run.savings_cents!)} in potential annual plan savings. Select Opportunity Hub to see the evidence.` : "The scan found no lower-priced qualifying plan." };
  }
  const step = run.steps.find(s => s.sponsor !== "TraceRoot" && (s.status === "running" || s.status === "retry"));
  const location = step?.sponsor === "Notte" ? "Utility Center" : "Bills";
  if (step?.status === "retry") return { title: "Awaiting Retry", speech: "I’m waiting to retry this step.", detail: step.detail, location };
  if (step) return { speech: step.sponsor === "Notte" ? "I’m comparing internet offers." : "I’m checking your transactions.", title: step.sponsor === "Notte" ? "Comparing Offers" : "Checking Transactions", detail: step.detail, location };
  return { title: "Scan Queued", speech: "Your savings scan is queued.", detail: "Your savings request is in the worker queue.", location: "Your Home" };
}
