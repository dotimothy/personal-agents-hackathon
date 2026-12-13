import { useState } from "react";
import { Activity, Bot, Cpu, Globe, MessageCircle } from "lucide-react";
import { money, type SavingsRun, type Sponsor } from "../lib/contracts";
import "./savings-activity.css";

const sponsors = [
  { name: "Photon", role: "Messaging", icon: MessageCircle, detail: "Receives savings requests from the linked messaging conversation." },
  { name: "OpenAI", role: "Request Routing", icon: Bot, detail: "Interprets the chat message and selects the savings workflow." },
  { name: "smol Machines", role: "Transaction Analysis", icon: Cpu, detail: "Runs a recurring-payment check on the demo ledger inside an ephemeral Linux machine." },
  { name: "Notte", role: "Offer Lookup", icon: Globe, detail: "Reads the merchant’s published internet offer so Recoup can compare the price and terms." },
  { name: "TraceRoot", role: "Scan Tracing", icon: Activity, detail: "Records a trace for the worker’s savings scan." },
] as const;
const labels = { used: "Used", local: "Local Fallback", running: "In Progress", skipped: "Skipped", retry: "Awaiting Retry" };
const time = (value: string) => new Date(value).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" });

export function SavingsActivity({ run }: {
  run: SavingsRun | null;
}) {
  const [selected, select] = useState<Sponsor | null>(null);
  const active = run?.steps.find(step => step.status === "running" && step.sponsor !== "TraceRoot");
  const sponsor = sponsors.find(item => item.name === (selected ?? active?.sponsor ?? (run?.finished_at ? "Notte" : "OpenAI")))!;
  const evidence = run?.steps.find(step => step.sponsor === sponsor.name);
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
          <p aria-live="polite">{run ? `${run.channel === "photon" ? "Photon" : "Dashboard Chat"} · ${time(run.started_at)} · ${running ? "In progress" : "Completed"}` : "Ask Recoup to check recurring payments and compare plan prices."}</p>
        </div>

      </div>
      <h3>Sponsor Technologies</h3>
      <div className="run-sponsors">
        {sponsors.map(({ name, role, icon: Icon }) => {
          const step = run?.steps.find(item => item.sponsor === name);
          return <button key={name} aria-pressed={sponsor.name === name} onClick={() => select(name)}>
            <Icon size={18} aria-hidden="true" /><strong>{name}</strong><span>{role}</span>
            <small data-status={step?.status}>{step ? labels[step.status] : run ? "Queued" : "Ready"}</small>
          </button>;
        })}
      </div>
      <div className="run-evidence" aria-live="polite">
        <div><strong>{sponsor.name}</strong>{evidence && <time dateTime={evidence.updated_at}>{time(evidence.updated_at)}</time>}
          <p>{evidence?.detail ?? sponsor.detail}</p>
          {evidence && run?.finished_at && <div className="run-next-check"><small>Next Run Check</small><p>{checks[sponsor.name]}</p></div>}</div>
        {run?.savings_cents != null && <div className="run-total"><small>Potential Annual Plan Savings</small><strong>{money(run.savings_cents)}</strong></div>}
      </div>
      {elapsed !== null && <dl className="run-metrics"><div><dt>Run Time</dt><dd>{(elapsed / 1000).toFixed(1)} s</dd></div></dl>}
    </section>
  );
}
