import { Activity, Bot, Cpu, Globe, MessageCircle } from "lucide-react";
import { moveStages, type MovePlan } from "../lib/move-state";
import { money, type BoardRequest, type RequestDetail, type SavingsRun, type Sponsor } from "../lib/contracts";
import { channelName, OperationLog } from "./request-activity";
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

type Usage = { status: string; work: string; detail?: string };

function sponsorUsage(name: Sponsor, run: SavingsRun | null, move: MovePlan | null | undefined,
  entry: BoardRequest | undefined, record: RequestDetail | null): Usage {
  const step = run?.steps.find(item => item.sponsor === name);
  const operations = record?.operations ?? [];
  const status = step ? labels[step.status] : "No Activity Recorded";
  const fallback = { status, work: sponsors.find(item => item.name === name)!.role };
  if (name === "Photon" && entry) {
    if (entry.platform === "web") return { status: "Skipped", work: "Dashboard Chat", detail: "This request came from dashboard chat." };
    if (record?.photon_inbound_verified || step?.status === "used" || entry.state !== "processed") {
      const delivery = record?.delivery;
      const detail = delivery === "accepted" ? "Photon authenticated the inbound message and accepted the reply for sending. Delivery confirmation is outside this log."
        : delivery === "paused" ? "Photon authenticated the inbound message. The outbound reply is paused."
        : delivery === "pending" || delivery === "sending" ? "Photon authenticated the inbound message. The reply is queued for sending."
        : "Photon authenticated the inbound message. Reply acceptance is pending or unavailable in this record.";
      return { status: "Used", work: channelName(entry) + " Inbound & Reply", detail };
    }
    return { ...fallback, detail: "This request is attributed to Photon in the message history." };
  }
  if (name === "OpenAI") {
    const route = operations.find(item => item.sponsor === name);
    if (route) return route.provider === "OpenAI"
      ? { status: "Used", work: "Intent & Reply Planning", detail: "The Responses API interpreted this request. Recoup controls approvals, calculations, and merchant actions." }
      : { status: "Local Fallback", work: "Rule-Based Routing", detail: "Recoup routed this request using local rules." };
    if (entry?.state === "routing") return { status: "In Progress", work: "Interpreting Request" };
  }
  if (name === "smol Machines") {
    const scan = operations.find(item => item.sponsor === name);
    if (step?.status === "used" || scan?.provider === "smol Machines" || scan?.provider === "Recurring Payments Checked In smol") {
      return { status: "Used", work: "Isolated Ledger Analysis", detail: step?.detail ?? scan?.detail };
    }
    if (scan) return { status: "Local Fallback", work: "Local Ledger Analysis", detail: step?.detail ?? scan.detail };
    if (move?.status === "scanning") return { status: "In Progress", work: "Matching Home Service Payments" };
  }
  if (name === "Notte") {
    const browserWork = operations.filter(item => item.sponsor === name && item.title !== "Read Internet Offer");
    const usedBrowser = browserWork.some(item => item.provider === "Notte");
    const usedLocalBrowser = browserWork.some(item => item.provider.startsWith("Local Chromium"));
    if (usedBrowser) return { status: usedLocalBrowser || step?.status === "local" ? "Used With Local Fallback" : "Used",
      work: run ? "Offer Lookup & Merchant Browser" : "Merchant Browser",
      detail: "Notte operated the demo merchant portal. The operations below show the recorded stages and the provider that performed each one." };
    if (step?.status === "used") return { status: usedLocalBrowser ? "Used With Local Fallback" : "Used",
      work: usedLocalBrowser ? "Offer Lookup & Merchant Browser" : "Read-Only Offer Lookup", detail: step.detail };
    if (usedLocalBrowser) return { status: "Local Fallback", work: "Local Merchant Browser", detail: "Local Chromium operated the demo merchant portal." };
  }
  if (name === "TraceRoot") {
    const spans = operations.filter(item => item.traced).length;
    if (spans || step?.status === "used") return { status: "Used", work: "Observability",
      detail: `${spans ? `Recorded ${spans} timed ${spans === 1 ? "operation" : "operations"} with spans.` : "Recorded a trace for this scan."} Cloud ingestion is outside this log.` };
  }
  return fallback;
}

export function SavingsActivity({ run, move, entry, record, selected, select }: {
  run: SavingsRun | null; move?: MovePlan | null; selected: Sponsor; select: (name: Sponsor) => void;
  entry?: BoardRequest; record: RequestDetail | null;
}) {
  const sponsor = sponsors.find(item => item.name === selected)!;
  const evidence = run?.steps.find(step => step.sponsor === sponsor.name);
  const usage = sponsorUsage(selected, run, move, entry, record);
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
    TraceRoot: "Compare timings for the same operation across runs.",
  };
  return (
    <section className="panel savings-activity" id="live-savings-run" tabIndex={-1} aria-labelledby="run-heading">
      <div className="run-header">
        <div><h2 id="run-heading">Live Savings Run</h2>
          <p aria-live="polite">{move ? `Moving Day #${move.plan_number} · ${moveStages[move.status][0]}` : run ? `Savings Scan #${run.id} · ${time(run.started_at)} · ${running ? "In Progress" : "Completed"}` : entry ? `Request #${entry.id} · ${channelName(entry)} · ${time(entry.received_at)}` : "Ask Recoup to check recurring payments and compare plan prices."}</p>
        </div>

      </div>
      <h3 id="sponsor-usage-heading">Sponsor Usage</h3>
      <div className="run-provider-list" role="group" aria-labelledby="sponsor-usage-heading">
        {sponsors.map(({ name }) => {
          const item = sponsorUsage(name, run, move, entry, record);
          return <button key={name} type="button" aria-pressed={selected === name} aria-controls="run-provider-evidence" onClick={() => select(name)}>
            <strong>{name}</strong><span>{item.work}</span><small data-usage={item.status}>{item.status}</small>
          </button>;
        })}
        <div className="run-unused-provider"><strong>Primitive</strong><span>Demo Email Uses A Local Mailbox</span><small>Not Used</small></div>
      </div>
      <div className="run-evidence" id="run-provider-evidence" aria-live="polite">
        <div><strong>{sponsor.name}</strong>{evidence && <time dateTime={evidence.updated_at}>{time(evidence.updated_at)}</time>}
          <p>{usage.detail ?? evidence?.detail ?? moveEvidence ?? (entry ? "No evidence recorded for this provider." : sponsor.detail)}</p>
          {selected === "Notte" && usage.detail && evidence?.detail && usage.detail !== evidence.detail && <p>{evidence.detail}</p>}
          {evidence && run?.finished_at && <div className="run-next-check"><small>Next Run Check</small><p>{checks[sponsor.name]}</p></div>}</div>
        {run?.savings_cents != null && <div className="run-total"><small>Potential Annual Plan Savings</small><strong>{money(run.savings_cents)}</strong></div>}
      </div>
      {record && entry && record.operations.some(op => selected === "TraceRoot" ? op.duration_ms != null : op.sponsor === selected) &&
        <OperationLog entry={entry} detail={record} sponsor={selected} />}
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
