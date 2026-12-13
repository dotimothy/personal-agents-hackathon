import { Activity, Bot, Cpu, Globe, MessageCircle } from "lucide-react";
import { moveStages, type MovePlan } from "../lib/move-state";
import { money, type SavingsRun, type Sponsor } from "../lib/contracts";
import "./savings-activity.css";

export const sponsors = [
  { name: "Photon", role: "Messaging", icon: MessageCircle, detail: "Receives savings requests from the linked messaging conversation." },
  { name: "OpenAI", role: "Request Routing", icon: Bot, detail: "Interprets the chat message and selects the savings workflow." },
  { name: "smol Machines", role: "Transaction Analysis", icon: Cpu, detail: "Runs a recurring-payment check on the demo ledger inside an ephemeral Linux machine." },
  { name: "Notte", role: "Offer Lookup", icon: Globe, detail: "Reads the merchant’s published internet offer so Recoup can compare the price and terms." },
  { name: "TraceRoot", role: "Scan Tracing", icon: Activity, detail: "Records a trace for the worker’s savings scan." },
] as const;
export const labels = { used: "Used", local: "Local Fallback", running: "In Progress", skipped: "Skipped", retry: "Awaiting Retry" };
const time = (value: string) => new Date(value).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" });

export function SavingsActivity({ run, move, selected, select }: {
  run: SavingsRun | null; move?: MovePlan | null; selected: Sponsor; select: (name: Sponsor) => void;
}) {
  const sponsor = sponsors.find(item => item.name === selected)!;
  const evidence = run?.steps.find(step => step.sponsor === sponsor.name);
  const moveEvidence = move && ({
    Photon: move.channel === "photon" ? "Received the move request through the linked Photon conversation." : "This move was requested from dashboard chat.",
    "smol Machines": move.checked ? `${move.executor}. Reviewed ${move.checked} transactions.` : "Waiting for the bill scan.",
    Notte: "Merchant page captures below show the browser provider and the reviewed service changes.",
    OpenAI: "See the routing decision in OpenAI Activity for the selected message.",
    TraceRoot: "Run Diagnostics shows measured operations for the selected request.",
  })[selected];
  const running = Boolean(run && !run.finished_at);
  const elapsed = run?.finished_at ? Math.max(0, Date.parse(run.finished_at) - Date.parse(run.started_at)) : null;
  const checks: Record<Sponsor, string> = {
    Photon: "Check whether Photon accepted the reply for the linked conversation.",
    OpenAI: "Check that follow-up questions resolve against the current ledger.",
    "smol Machines": "For a repeat run, compare the recurring-payment list with the previous ledger scan.",
    Notte: "Recheck the published offer before changing service.",
    TraceRoot: "Compare the recorded trace with the preceding run.",
  };
  return (
    <section className="panel savings-activity" id="live-savings-run" tabIndex={-1} aria-labelledby="run-heading">
      <div className="run-header">
        <div><h2 id="run-heading">Live Savings Run</h2>
          <p aria-live="polite">{move ? `Moving Day · ${move.city ?? "Destination Pending"} · ${moveStages[move.status][0]}` : run ? `${run.channel === "photon" ? "Photon" : "Dashboard Chat"} · ${time(run.started_at)} · ${running ? "In progress" : "Completed"}` : "Ask Recoup to check recurring payments and compare plan prices."}</p>
        </div>

      </div>
      <h3>{move && selected === "Notte" ? "Merchant Browser" : sponsor.role}</h3>
      <div className="run-evidence" aria-live="polite">
        <div><strong>{sponsor.name}</strong>{evidence && <time dateTime={evidence.updated_at}>{time(evidence.updated_at)}</time>}
          <p>{moveEvidence ?? evidence?.detail ?? sponsor.detail}</p>
          {evidence && run?.finished_at && <div className="run-next-check"><small>Next Run Check</small><p>{checks[sponsor.name]}</p></div>}</div>
        {run?.savings_cents != null && <div className="run-total"><small>Potential Annual Plan Savings</small><strong>{money(run.savings_cents)}</strong></div>}
      </div>
      {move && <><h3>Move Timeline</h3><ol className="run-timeline">
        {(move.timeline?.length ? move.timeline : [move]).map((event, index) => <li key={index}>
          <b>{moveStages[event.status][0]}</b><br/><time dateTime={event.updated_at}>{time(event.updated_at)}</time>
        </li>)}
      </ol></>}
      {run && <><h3>Run Timeline</h3><ol className="run-timeline">
        {(run.timeline ?? run.steps).map((event, index) => <li key={index}>
          <button onClick={() => select(event.sponsor)}><span>{event.sponsor}</span><small>{labels[event.status]}</small></button>
          <time dateTime={event.updated_at}>{time(event.updated_at)}</time>
        </li>)}
      </ol></>}
      {elapsed !== null && <dl className="run-metrics"><div><dt>Run Time</dt><dd>{(elapsed / 1000).toFixed(1)} s</dd></div></dl>}
    </section>
  );
}
