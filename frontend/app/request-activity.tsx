import { useEffect, useState } from "react";
import { money, type BoardRequest, type RequestDetail, type Sponsor } from "../lib/contracts";

const clock = (stamp: string) => new Date(stamp).toLocaleTimeString([], {hour:"numeric", minute:"2-digit", second:"2-digit"});
const platforms: Record<string,string> = {web:"Dashboard Chat", whatsapp:"WhatsApp", whatsapp_business:"WhatsApp Business", imessage:"iMessage", sms:"SMS", telegram:"Telegram", photon:"Photon"};
const workflows = {savings:"Savings Scan", move:"Moving Day", gym:"Gym Cancellation"};
export function channelName(entry: BoardRequest) { return platforms[entry.platform] ?? "Photon"; }

export function MessageFeed({entries, selected, choose, detail}: {
  detail: RequestDetail | null; entries: BoardRequest[]; selected: number | null; choose: (id: number | null) => void;
}) {
  const [open, setOpen] = useState(false);
  const current = entries.find(e => e.id === selected) ?? entries[0];
  useEffect(() => { if (!entries.length) setOpen(false); }, [entries.length]);
  if (!current) return <div className="map-incoming">Incoming Messages · Waiting For A Request</div>;
  return <section className="map-incoming" aria-label="Incoming Messages">
    <div className="incoming-head"><b>{channelName(current)}</b><time dateTime={current.received_at}>{clock(current.received_at)}</time>
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Hide History" : "Message History"}</button>
      {selected !== null && <button onClick={() => choose(null)}>Follow Latest</button>}
    </div>
    <p aria-live="polite">{current.content}</p>
    <small>{current.state === "received" ? "Received · Waiting For Agent" : current.state === "routing" ? "Agent Is Reading" :
      current.workflow ? workflows[current.workflow] : "Answered In Chat"}</small>
    {detail && <div className="request-outcome" aria-live="polite">
      {detail.gym_annual_cents != null && <b>Gym Cancellation Verified · {money(detail.gym_annual_cents)}/Year Estimated Savings</b>}
      {Boolean(detail.savings?.savings_cents) && <b>Lower-Priced Plan Found · {money(detail.savings!.savings_cents!)}/Year Potential Savings</b>}
      {detail.move?.timeline?.some(e => e.status === "old_cancelled") && <b>Old Service Cancellations Verified</b>}
    </div>}
    {detail?.reply && <details className="incoming-reply"><summary>Agent Reply{detail.delivery === "accepted" ? " · Accepted By Photon" : ""}</summary>
      <p>{detail.reply}</p></details>}
    {open && <ol className="incoming-list">{entries.map(entry => <li key={entry.id}>
      <button aria-pressed={current.id === entry.id} onClick={() => {choose(entry.id);setOpen(false);}}>
        <b>{channelName(entry)} · {clock(entry.received_at)}</b><span>{entry.content}</span>
      </button></li>)}</ol>}
  </section>;
}

export function OperationLog({entry, detail, sponsor}: {entry: BoardRequest; detail: RequestDetail; sponsor: Sponsor}) {
  const operations = detail.operations;
  const measurements = operations.filter(op => op.duration_ms != null);
  const slowest = measurements.reduce<typeof measurements[number] | undefined>((max,op) =>
    !max || op.duration_ms! > max.duration_ms! ? op : max, undefined);
  const retries = detail.savings?.timeline?.filter(event => event.status === "retry").length ?? 0;
  const rows = sponsor === "TraceRoot" ? measurements : operations.filter(op => op.sponsor === sponsor);
  return <section className="operation-log" aria-label="Provider Activity">
    <h3>{sponsor === "TraceRoot" ? "Run Diagnostics" : sponsor + " Activity"}</h3>
    {sponsor === "Photon" && <p>{channelName(entry)} · {clock(entry.received_at)}<br/>{entry.content}</p>}
    {sponsor === "OpenAI" && <blockquote>{entry.content}</blockquote>}
    {sponsor === "TraceRoot" && slowest && <p><b>Slowest Measured Step</b><br/>{slowest.title} · {slowest.duration_ms} ms.
      {slowest.previous_ms != null ? ` Previous comparable operation: ${slowest.previous_ms} ms (${Math.abs(slowest.duration_ms! - slowest.previous_ms)} ms difference).`
        : " Compare this step on the next run to see whether latency improves."} Recorded scan retries: {retries}.</p>}
    <ol>{rows.map((op,index) => <li key={index}>
      <b>{op.title}</b><small>{op.provider} · {clock(op.stamp)}{op.duration_ms !== null ? ` · ${op.duration_ms} ms` : ""}
        {sponsor === "TraceRoot" ? (op.traced ? " · TraceRoot Span" : " · Local Timing") : ""}</small>
      <p>{op.detail}</p>
      {op.ledger && sponsor === "smol Machines" && <details><summary>Scanned Transactions ({op.ledger.length})</summary>
        <ul className="scan-input">{op.ledger.map((tx,i) => <li key={i}><b>{tx.merchant}</b>
          <span>{new Intl.NumberFormat(undefined,{style:"currency",currency:tx.currency}).format(tx.amount_cents/100)}</span>
          <small>{tx.posted_on} · {tx.result}</small></li>)}</ul></details>}
    </li>)}</ol>
    {!rows.length && sponsor !== "Photon" && <p>No detailed operations recorded for this provider on this request.</p>}
    {sponsor === "OpenAI" && detail.reply && <details><summary>Agent Reply</summary><p>{detail.reply}</p></details>}
  </section>;
}
