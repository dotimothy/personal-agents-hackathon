import { useEffect, useRef, useState, type CSSProperties } from "react";
import { DemoRestart } from "./auto-mode";
import { channelName, MessageFeed } from "./request-activity";
import { BrowserViewer } from "./browser-viewer";
import { BoardTerrain } from "./board-terrain";
import { MerchantView } from "./merchant-view";
import { ShowcaseTabs } from "./showcase-nav";
import { SavingsActivity, sponsors, labels } from "./savings-activity";
import { moveStages } from "../lib/move-state";
import { cancellationPieces } from "../lib/board-pieces";
import { boardState } from "../lib/board-state";
import "./board-flow.css";
import {
  BookOpen,
  Bolt,
  Maximize2,
  Minimize2,
  MessageCircle,
  Dumbbell,
  Flag,
  Gift,
  House,
  Landmark,
  ListChecks,
  Receipt,
  RotateCcw,
  ShoppingBag,
  Ticket,
  Vault,
} from "lucide-react";
import { request, label, type RequestDetail, type Mission, type Dashboard, type Sponsor } from "../lib/contracts";

// Map coordinates are percentages of the terrain, with a taller route on phones.
type MapPlace = { name: string; icon: typeof House; point: number[]; description: string; view?: string };
const spaces: MapPlace[] = [
  { name: "Your Home", icon: House, point: [14, 21, 18, 13], description: "The explorer starts here. Select Save Money to scan your demo transactions." },
  { name: "Subscriptions", icon: Receipt, point: [38, 18, 50, 11], description: "Review recurring charges and automatic scan settings.", view: "Settings" },
  { name: "Bills", icon: Landmark, point: [65, 20, 82, 13], description: "Review the demo transactions Recoup uses to find savings.", view: "Transactions" },
  { name: "Refunds", icon: RotateCcw, point: [87, 23, 82, 25], description: "Review price adjustment messages and refund status.", view: "Inbox" },
  { name: "Utility Center", icon: Bolt, point: [79, 49, 83, 43], description: "Review utility and internet findings from your automatic scans.", view: "Settings" },
  { name: "Training Center", icon: BookOpen, point: [88, 76, 82, 61], description: "There are no active missions at the Training Center." },
  { name: "Rewards Center", icon: Gift, point: [72, 88, 82, 84], description: "Review your card rewards and recent comparisons.", view: "My Cards" },
  { name: "Opportunity Hub", icon: Flag, point: [50, 82, 50, 91], description: "Review the savings opportunities Recoup has found.", view: "Agent Missions" },
  { name: "Free Trials", icon: Ticket, point: [28, 89, 18, 89], view: "Transactions", description: "Review trial renewals and merchant-confirmed cancellations in your transactions." },
  { name: "Your Vault", icon: Vault, point: [12, 74, 17, 70], description: "See savings and refunds that Recoup has verified.", view: "Your Vault" },
  { name: "Shopping District", icon: ShoppingBag, point: [37, 57, 17, 49], description: "Compare card rewards for a purchase.", view: "My Cards" },
  { name: "Gym", icon: Dumbbell, point: [12, 42, 17, 29], description: "Review membership terms and cancellation progress.", view: "Agent Missions" },
];
type VisitTarget = { kind: "place"; place: MapPlace } | { kind: "offer" } | { kind: "sponsor"; name: Sponsor };
type MapVisit = { id: number; target: VisitTarget; point: number[]; anchor: HTMLButtonElement };
const landmarks = spaces.map(space => space.point);
const stops = [[25,31,48,25], [48,32,53,38], [60,49,48,50], [55,66,51,64], [26,71,48,79]];
const position = ([x, y, mobileX, mobileY]: number[]) => ({
  "--x": x + "%", "--y": y + "%", "--mx": mobileX + "%", "--my": mobileY + "%",
} as CSSProperties);
export function Board({ mission, data, disabled, offline, start, reduced, select, openChat, expanded, setExpanded, detailsOpen, setDetailsOpen }: {
  mission?: Mission; data: Dashboard | null; disabled: boolean; offline: boolean; start: () => Promise<void>;
  openChat: () => void; detailsOpen: boolean; setDetailsOpen: (open: boolean) => void;
  expanded: boolean; setExpanded: (expanded: boolean) => void;
  reduced: boolean; select: (name: string) => void;
}) {
  const drawerButton = useRef<HTMLButtonElement>(null);
  const drawerAnchor = useRef<HTMLButtonElement | null>(null);
  const placeDialog = useRef<HTMLDialogElement>(null);
  const visitCounter = useRef(0);
  const pendingVisit = useRef<number | null>(null);
  const [visit, setVisit] = useState<MapVisit | null>(null);
  const [arrived, setArrived] = useState<number | null>(null);
  const walking = visit !== null && arrived !== visit.id;
  const place = visit && arrived === visit.id && visit.target.kind === "place" ? visit.target.place : null;
  const destination = place?.view;
  useEffect(() => {
    if (place && !placeDialog.current?.open) placeDialog.current?.showModal();
  }, [place]);
  function clearVisit() {
    pendingVisit.current = null;
    setVisit(null);
  }
  function closeDetails() {
    setDetailsOpen(false);
    clearVisit();
    (drawerAnchor.current ?? drawerButton.current)?.focus();
  }
  useEffect(() => {
    if (!expanded && !detailsOpen && !walking) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
      if (detailsOpen) closeDetails();
      else if (pendingVisit.current !== null) clearVisit();
      else if (expanded) setExpanded(false);
    };
    const previous = document.body.style.overflow;
    if (expanded) document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => { window.removeEventListener("keydown", onKey); document.body.style.overflow = previous; };
  }, [expanded, detailsOpen, walking, setExpanded, setDetailsOpen]);
  const [starting, setStarting] = useState(false);
  const [pinned, setPinned] = useState<number | null>(null);
  const entries = data?.board_requests ?? [];
  const hasDashboard = data !== null;
  const latestWhatsAppId = entries.find(item => item.platform === "whatsapp" || item.platform === "whatsapp_business")?.id;
  const lastWhatsAppId = useRef<number | null>(null);
  useEffect(() => {
    if (!hasDashboard) return;
    if (latestWhatsAppId && lastWhatsAppId.current !== null && latestWhatsAppId > lastWhatsAppId.current) {
      setPinned(null);
    }
    lastWhatsAppId.current = latestWhatsAppId ?? 0;
  }, [hasDashboard, latestWhatsAppId]);
  const entry = entries.find(item => item.id === pinned) ?? entries[0];
  const [detail, setDetail] = useState<RequestDetail | null>(null);
  const [logError, setLogError] = useState(false);
  const requestId = entry?.id;
  useEffect(() => {
    if (requestId === undefined) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function readDetail() {
      try {
        const result = await request<RequestDetail>("board/requests/" + requestId);
        if (active) { setDetail(result); setLogError(false); }
      } catch { if (active) setLogError(true); }
      if (active) timer = setTimeout(readDetail, 1500);
    }
    void readDetail();
    return () => { active = false; clearTimeout(timer); };
  }, [requestId, entry?.state]);
  const record = detail?.id === entry?.id ? detail : null;
  const replay = pinned !== null && entry?.id === pinned;
  const incoming = entry && entry.state !== "processed";
  const invitation = replay ? null : data?.demo_invitation ?? null;
  const run = replay ? record?.savings ?? null : invitation ? null : data?.savings_run ?? null;
  const inspectedRun = entry ? record?.savings ?? null : run;
  const finished = run?.finished_at;
  const [settled, setSettled] = useState<string | null>(null);
  useEffect(() => {
    if (!finished || replay) return;
    const remaining = Date.parse(finished) + 10000 - Date.now();
    if (remaining <= 0) { setSettled(finished); return; }
    const timer = window.setTimeout(() => setSettled(finished), remaining);
    return () => window.clearTimeout(timer);
  }, [finished, replay]);
  const [selection, setSelection] = useState<{key: string; name: Sponsor} | null>(null);
  const selectionKey = entry ? "request-" + entry.id : "run-" + (run?.id ?? 0);
  const currentSponsor = run?.steps.find(step => step.status === "running" && step.sponsor !== "TraceRoot")?.sponsor
    ?? (run?.finished_at ? "Notte" : "Photon");
  const chooseSponsor = (name: Sponsor) => setSelection({key: selectionKey, name});
  const state = boardState(run, invitation, Boolean(finished && !replay && finished === settled));
  const merchantActive = mission && ["queued", "executing", "verifying"].includes(mission.status);
  const recentOutcome = mission && run?.finished_at && ["completed", "paused", "rejected"].includes(mission.status)
    && Date.parse(mission.updated_at) >= Date.parse(run.finished_at);
  const followMerchant = replay ? entry?.workflow === "gym" : merchantActive || (!invitation && recentOutcome);
  const move = replay ? record?.move : data?.move_plan;
  const pieces = cancellationPieces(replay && !record?.includes_gym ? undefined : mission, move, replay ? null : data).map(piece => ({...piece, landmark: spaces.findIndex(space => space.name === piece.category)}));
  const moveStage = move && !invitation && (!run || move.updated_at >= run.started_at) &&
    (!followMerchant || !mission || move.updated_at >= mission.updated_at) ? moveStages[move.status] : null;
  const activeTrial = !replay && data?.free_trials?.find(trial => trial.state === "verifying");
  const activeTicket = !replay && (data?.concert_state === "requested" || data?.concert_state === "verifying");
  const selected = selection?.key === selectionKey ? selection.name
    : incoming ? (entry.state === "received" ? "Photon" : "OpenAI")
    : activeTrial || activeTicket ? "Notte" : moveStage ? (move?.status === "scanning" ? "smol Machines" : "Notte") : currentSponsor;
  const answered = entry?.state === "processed" && !entry.workflow && (replay ||
    ((!run || (finished && entry.received_at >= finished)) && !merchantActive &&
     (!mission || entry.received_at >= mission.updated_at) && (!move || entry.received_at >= move.updated_at)));
  const location = incoming ? "Your Home" : activeTicket ? "Refunds" : activeTrial ? "Free Trials" : answered ? "Your Home" : moveStage ? moveStage[1] : followMerchant ? (mission?.status === "completed" ? "Your Vault" : "Gym") : state.location;
  const activeSpace = spaces.find(space => space.name === location)!;
  const messageSponsor = incoming ? (entry.state === "received" ? "Photon" : "OpenAI") : !activeTicket && !activeTrial && answered && entry.platform !== "web" ? "Photon" : null;
  const activeMoveSponsor = move?.status === "scanning" ? "smol Machines"
    : move?.status === "executing" || move?.status === "enrolling" ? "Notte" : null;
  const liveSponsor = messageSponsor ?? (invitation && ["pending", "sending", "accepted"].includes(invitation) ? "Photon" : null) ?? activeMoveSponsor ?? (activeTrial || activeTicket ? "Notte"
    : !followMerchant && !moveStage && run?.steps.find(step => step.status === "running" && step.sponsor !== "TraceRoot")?.sponsor);
  const explorerPoint = visit?.point ?? (liveSponsor ? stops[sponsors.findIndex(s => s.name === liveSponsor)] : activeSpace.point);
  const liveRequest = replay ? undefined : entry?.id;
  const previousRequest = useRef(liveRequest);
  useEffect(() => {
    if (liveRequest !== undefined && liveRequest !== previousRequest.current) clearVisit();
    previousRequest.current = liveRequest;
  }, [liveRequest]);
  const activeLabel = replay && !record && !incoming ? "Opening Request" : incoming ? (entry.state === "received" ? "Message Received" : "Routing Request") : activeTicket ? "Checking Ticket Cancellation" : activeTrial ? "Checking Trial Cancellation" : answered ? "Message Answered" : moveStage ? moveStage[0] : followMerchant && mission ? label(mission.current_action) : starting ? "Starting Scan" : state.title;
  const statusMode = replay ? "Request Replay" : offline ? "Updates Paused" : !data ? "Connecting" : "Live Status";
  function explorerMessage() {
    if (walking && visit) {
      const destination = visit.target.kind === "place" ? visit.target.place.name
        : visit.target.kind === "sponsor" ? visit.target.name : "Opportunity Hub";
      return `I’m heading to ${destination}.`;
    }
    if (!data) return "I’m connecting to the board.";
    if (offline && !replay) return "I’m waiting to reconnect.";
    if (incoming) return entry.state === "received" ? "I got your message." : "I’m reading your request.";
    if (replay && !record) return "I’m opening this request.";
    if (activeTicket) return "I’m checking the John Summit ticket refund with the merchant.";
    if (activeTrial) return `I’m checking the ${activeTrial.merchant} cancellation before its renewal.`;
    if (answered) {
      const reply = record?.reply?.trim();
      if (!reply) return "I answered your message in chat.";
      return reply.length > 100 ? reply.slice(0, 97).trimEnd() + "…" : reply;
    }
    if (moveStage && move) return move.estimated_old_monthly_avoided_cents != null
      ? `$${(move.estimated_old_monthly_avoided_cents / 100).toFixed(2)}/month in estimated old-home bills avoided.` : moveStage[2];
    if (followMerchant && mission) {
      switch (mission.status) {
        case "queued": return "I’ve queued the gym cancellation.";
        case "executing": return "I’m cancelling the gym membership.";
        case "verifying": return "I’m checking the merchant’s confirmation.";
        case "completed": return "I verified the gym cancellation.";
        case "paused": return "I’ve paused the gym cancellation for review.";
        case "rejected": return "The gym cancellation was declined.";
        default: return label(mission.current_action);
      }
    }
    if (starting) return "I’m starting your scan.";
    return state.speech;
  }
  const speech = explorerMessage();
  const focusEvidence = (anchor: HTMLButtonElement) => {
    drawerAnchor.current = anchor;
    setDetailsOpen(true);
    requestAnimationFrame(() => document.getElementById("live-savings-run")?.focus({ preventScroll: true }));
  };
  function openOffer(anchor: HTMLButtonElement) {
    const scanRequest = entries.find(item => item.workflow === "savings" && item.workflow_id === run?.id);
    if (scanRequest) {
      setPinned(scanRequest.id);
      setSelection({ key: "request-" + scanRequest.id, name: "Notte" });
    } else chooseSponsor("Notte");
    focusEvidence(anchor);
  }
  function walkTo(target: VisitTarget, point: number[], anchor: HTMLButtonElement) {
    const id = ++visitCounter.current;
    pendingVisit.current = id;
    setDetailsOpen(false);
    setVisit({ id, target, point, anchor });
  }
  function finishVisit(id: number) {
    if (id !== pendingVisit.current || id !== visit?.id) return;
    pendingVisit.current = null;
    setArrived(id);
    if (visit.target.kind === "offer") openOffer(visit.anchor);
    if (visit.target.kind === "sponsor") {
      chooseSponsor(visit.target.name);
      focusEvidence(visit.anchor);
    }
  }
  return (
    <section aria-label="Saving Board" className="panel board-panel" data-expanded={expanded}>
      <div className="section-heading">
        <span className="map-brand"><img src="/recoup-saver.png" width="36" height="36" alt="" /><b>Recoup.</b></span><h1>Saving Board</h1>{data?.demo_auto_approve && <span className="approval-flag">Demo Auto-Approval On</span>}
      </div>
      {!replay && data && <BrowserViewer session={data.browser_session ?? null} />}
      {expanded && entry && <button key={entry.id} type="button" className="map-message-preview" data-reduced={reduced} aria-controls="map-run-details"
        aria-expanded={detailsOpen} onClick={event => { clearVisit(); drawerAnchor.current = event.currentTarget; setDetailsOpen(true); }}>
        <b>{channelName(entry)} <time dateTime={entry.received_at}>{new Date(entry.received_at).toLocaleTimeString([], {hour:"numeric", minute:"2-digit", second:"2-digit"})}</time></b>
        <span>{entry.content}</span><small aria-live="polite">{activeLabel}</small>
      </button>}
      {!expanded && <MessageFeed detail={record} entries={entries} selected={pinned} choose={setPinned} />}
      <div className="board-dock">
        {expanded && <ShowcaseTabs current="/?view=board" />}
        <div className="board-flow">
          <div role="status" aria-atomic="true"><small className="board-status-mode">{statusMode}</small><b>{activeLabel}</b><p>{incoming || answered ? entry?.content : moveStage ? moveStage[2] : followMerchant ? speech : state.detail}</p></div>
          <button className="primary" disabled={disabled || starting || Boolean(run && !run.finished_at)} onClick={async () => {
            clearVisit();
            setPinned(null);
            setStarting(true);
            try { await start(); } finally { setStarting(false); }
          }}>{starting ? "Starting Scan" : run && !run.finished_at ? "Scan In Progress" : "Save Money"}</button>
          {expanded && <button type="button" className="quiet map-chat" aria-label="Message Recoup" title="Message Recoup" onClick={() => { clearVisit(); openChat(); }}><MessageCircle size={18} /></button>}
          {expanded && <button type="button" ref={drawerButton} className="quiet map-run-toggle"
            aria-expanded={detailsOpen} aria-controls="map-run-details" aria-label="Run Details" title="Run Details"
            onClick={() => { clearVisit(); drawerAnchor.current = drawerButton.current; setDetailsOpen(!detailsOpen); }}>
            <ListChecks size={17} aria-hidden="true" /><span>Run Details</span>
          </button>}
          {expanded && data?.demo_session && <DemoRestart compact session={data.demo_session} messaging={data.photon_enabled} reduced={reduced} />}
          <button className="quiet board-expand" aria-pressed={expanded} aria-label={expanded ? "Exit Full Screen" : "Full Screen"}
            title={expanded ? "Exit Full Screen" : "Full Screen"} onClick={() => { clearVisit(); setDetailsOpen(false); setExpanded(!expanded); }}>
            {expanded ? <Minimize2 size={16} aria-hidden="true" /> : <Maximize2 size={16} aria-hidden="true" />}
            <span>{expanded ? "Exit Full Screen" : "Full Screen"}</span>
          </button>
        </div>
      </div>
      <div className="board-layout">
        <div className="frame"><div className="board"><div className="meadow">
          <div className="map-content">
            <BoardTerrain speech={speech} pieces={pieces} inventoryReady={replay ? Boolean(record) : Boolean(data)} landmarks={landmarks}
              point={[explorerPoint[0] + 2, explorerPoint[1] + 6]} mobilePoint={[explorerPoint[2] + 4, explorerPoint[3] + 5]}
              reduced={reduced} visit={walking ? visit.id : null} onArrival={finishVisit} />
            <svg className="map-paths" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              {[0, 2].map(offset => <g key={offset} className={offset ? "phone-path" : "wide-path"}>
                <polygon points={spaces.map(s => s.point.slice(offset,offset+2).join(",")).join(" ")} />
                <polyline points={stops.map(p => p.slice(offset,offset+2).join(",")).join(" ")} />
              </g>)}
            </svg>
            {spaces.map(space => {
              const { name, icon: Icon, point } = space;
              const offer = name === "Opportunity Hub" && Boolean(run);
              return <button key={name} className="map-place" style={position(point)}
              data-piece={pieces.find(piece => piece.category === name)?.phase}
              data-walking={walking && (visit.target.kind === "place" ? visit.target.place === space : visit.target.kind === "offer" && offer)}
              aria-label={name} aria-current={name === location ? "location" : undefined}
              aria-haspopup={offer ? undefined : "dialog"} aria-controls={offer ? "map-run-details" : undefined}
              onClick={event => walkTo(offer ? { kind: "offer" } : { kind: "place", place: space }, point, event.currentTarget)}>
              <Icon size={20} aria-hidden="true"/><span>{name}</span>
              {name === "Opportunity Hub" && Boolean(run?.finished_at && run.savings_cents) && <small className="map-offer-badge">View Offer</small>}
            </button>;
            })}
            {sponsors.map(({ name, icon: Icon }, i) => {
              const step = !moveStage && run?.steps.find(item => item.sponsor === name);
              return <button className="map-stop" data-live={liveSponsor ? name === liveSponsor : step && step.status === "running"} key={name} style={position(stops[i])} aria-pressed={selected === name}
                data-walking={walking && visit.target.kind === "sponsor" && visit.target.name === name}
                aria-label={name + " · " + (step ? labels[step.status] : "Ready")} aria-controls="map-run-details"
                onClick={event => walkTo({ kind: "sponsor", name }, stops[i], event.currentTarget)}>
                <Icon size={16} aria-hidden="true"/><span>{name}</span></button>;
            })}
          </div>
        </div></div></div>
        <aside id="map-run-details" className="map-inspector" aria-label="Run Details" data-overlay={detailsOpen}
          hidden={expanded && !detailsOpen}>
          {detailsOpen && <button type="button" className="quiet drawer-close" onClick={closeDetails}>Close Details</button>}
          {expanded && <MessageFeed detail={record} entries={entries} selected={pinned} choose={setPinned} />}
          <div className="map-legend"><span>Destinations</span><span>Sponsor Technologies</span></div>
          {pieces.length > 0 && <section className="explorer-inventory" aria-label="Explorer Inventory" aria-live="polite">
            {(["carrying", "pocketed"] as const).map(phase => {
              const items = pieces.filter(piece => piece.phase === phase);
              return items.length > 0 && <div key={phase}><b>{phase === "carrying" ? "In Hand" : "In Sash"}</b>
                <ul>{items.map(piece => <li key={piece.key}>{piece.name}</li>)}</ul></div>;
            })}
          </section>}
          {logError && <p role="status">Waiting to reconnect to the activity log.</p>}
          <SavingsActivity run={inspectedRun} move={entry ? record?.move : moveStage ? move : null}
            entry={entry} record={record} selected={selected} select={chooseSponsor} />
          {!replay && <MerchantView frames={data?.cancellation_frames ?? []} active={mission?.status === "executing" ||
            move?.status === "executing" || move?.status === "enrolling"} />}
      {move && moveStage && move.checked > 0 && <details open className="board-details">
        <summary>Old Bills Reviewed · {move.checked} Transactions</summary>
        {move.estimated_old_monthly_avoided_cents != null && <p><strong>
          ${(move.estimated_old_monthly_avoided_cents / 100).toFixed(2)}/month in estimated old-home bills avoided.
        </strong> Based on the last bills. Replacement costs are separate.</p>}
        <p>{move.executor} reviewed the ledger for the move{move.city ? " to " + move.city : ""}.</p>
        <ul>{move.services.map(s => <li key={s.account + s.merchant}><b>{s.merchant}</b> · {s.charges} charges · {
          s.kind === "portable" ? "Keep across move" : s.kind === "review" ? "Separate review" :
          `Last bill $${(s.last_amount_cents / 100).toFixed(2)} · ${s.last_posted_on}`
        }</li>)}</ul>
      </details>}
        </aside>
      </div>
      {!expanded && <ShowcaseTabs current="/?view=board" />}
      <dialog className="map-place-dialog" ref={placeDialog} aria-labelledby="map-place-title" onClose={() => {
        visit?.anchor.focus({ preventScroll: true });
        clearVisit();
      }}>
        {place && <div className="modal-inner">
          <div className="section-heading">
            <h2 id="map-place-title">{place.name}</h2>
            <button type="button" className="quiet" onClick={() => placeDialog.current?.close()}>Close</button>
          </div>
          <p>{place.description}</p>
          {place.name === "Free Trials" && <ul>{data?.free_trials?.map(trial =>
            <li key={trial.source_id}>{trial.merchant} · {trial.ends_on} · {label(trial.state)}</li>)}</ul>}
          {destination && <button type="button" className="primary" onClick={() => {
            placeDialog.current?.close();
            select(destination);
          }}>Open {destination}</button>}
        </div>}
      </dialog>
    </section>
  );
}
