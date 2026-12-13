import { useEffect, useRef, useState, type CSSProperties } from "react";
import { MessageFeed, OperationLog } from "./request-activity";
import { BoardTerrain } from "./board-terrain";
import { MerchantView } from "./merchant-view";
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
  Dumbbell,
  Flag,
  Gift,
  House,
  Landmark,
  Receipt,
  RotateCcw,
  ShoppingBag,
  Ticket,
  Vault,
} from "lucide-react";
import { request, label, type RequestDetail, type Mission, type Dashboard, type Sponsor } from "../lib/contracts";

// Map coordinates are percentages of the terrain, with a taller route on phones.
const spaces = [
  { name: "Your Home", icon: House, point: [14, 21, 18, 13] },
  { name: "Subscriptions", icon: Receipt, point: [38, 18, 50, 11] },
  { name: "Bills", icon: Landmark, point: [65, 20, 82, 13] },
  { name: "Refunds", icon: RotateCcw, point: [87, 23, 82, 25] },
  { name: "Utility Center", icon: Bolt, point: [79, 49, 83, 43] },
  { name: "Training Center", icon: BookOpen, point: [88, 76, 82, 61] },
  { name: "Rewards Center", icon: Gift, point: [72, 88, 82, 84] },
  { name: "Opportunity Hub", icon: Flag, point: [50, 82, 50, 91] },
  { name: "Free Trials", icon: Ticket, point: [28, 89, 18, 89] },
  { name: "Your Vault", icon: Vault, point: [12, 74, 17, 70] },
  { name: "Shopping District", icon: ShoppingBag, point: [37, 57, 17, 49] },
  { name: "Gym", icon: Dumbbell, point: [12, 42, 17, 29] },
];
const landmarks = spaces.map(space => space.point);
const stops = [[25,31,48,25], [48,32,53,38], [60,49,48,50], [55,66,51,64], [26,71,48,79]];
const position = ([x, y, mobileX, mobileY]: number[]) => ({
  "--x": x + "%", "--y": y + "%", "--mx": mobileX + "%", "--my": mobileY + "%",
} as CSSProperties);
export function Board({ mission, data, disabled, start, reduced, select }: {
  mission?: Mission; data: Dashboard | null; disabled: boolean; start: () => Promise<void>;
  reduced: boolean; select: (name: string) => void;
}) {
  const panel = useRef<HTMLElement>(null);
  const [expanded, setExpanded] = useState(false);
  async function toggleFullScreen() {
    if (expanded && document.fullscreenElement) await document.exitFullscreen();
    else if (!expanded && panel.current?.requestFullscreen) {
      try { await panel.current.requestFullscreen(); } catch { /* Embedded browsers can still expand the board. */ }
    }
    setExpanded(!expanded);
  }
  useEffect(() => {
    const sync = () => setExpanded(document.fullscreenElement === panel.current);
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);
  useEffect(() => {
    if (!expanded) return;
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") setExpanded(false); };
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => { window.removeEventListener("keydown", onKey); document.body.style.overflow = previous; };
  }, [expanded]);
  const [starting, setStarting] = useState(false);
  const [pinned, setPinned] = useState<number | null>(null);
  const entries = data?.board_requests ?? [];
  const entry = entries.find(item => item.id === pinned) ?? entries[0];
  const [detail, setDetail] = useState<RequestDetail | null>(null);
  const [logError, setLogError] = useState(false);
  useEffect(() => {
    if (!entry) return;
    let active = true;
    request<RequestDetail>("board/requests/" + entry.id).then(result => {
      if (active) { setDetail(result); setLogError(false); }
    }).catch(() => { if (active) setLogError(true); });
    return () => { active = false; };
  }, [entry, data]);
  const record = detail?.id === entry?.id ? detail : null;
  const replay = pinned !== null && entry?.id === pinned;
  const incoming = entry && entry.state !== "processed";
  const invitation = replay ? null : data?.demo_invitation ?? null;
  const run = replay ? record?.savings ?? null : invitation ? null : data?.savings_run ?? null;
  const [selection, setSelection] = useState<{key: string; name: Sponsor} | null>(null);
  const selectionKey = entry ? "request-" + entry.id : "run-" + (run?.id ?? 0);
  const currentSponsor = run?.steps.find(step => step.status === "running" && step.sponsor !== "TraceRoot")?.sponsor
    ?? (run?.finished_at ? "Notte" : "Photon");
  const chooseSponsor = (name: Sponsor) => setSelection({key: selectionKey, name});
  const state = boardState(run, invitation);
  const merchantActive = mission && ["queued", "executing", "verifying"].includes(mission.status);
  const recentOutcome = mission && run?.finished_at && ["completed", "paused", "rejected"].includes(mission.status)
    && Date.parse(mission.updated_at) >= Date.parse(run.finished_at);
  const followMerchant = replay ? entry?.workflow === "gym" : merchantActive || (!invitation && recentOutcome);
  const move = replay ? record?.move : data?.move_plan;
  const pieces = cancellationPieces(replay && !record?.includes_gym ? undefined : mission, move).map(piece => ({...piece, landmark: spaces.findIndex(space => space.name === piece.category)}));
  const moveStage = move && !invitation && (!run || move.updated_at >= run.started_at) &&
    (!followMerchant || !mission || move.updated_at >= mission.updated_at) ? moveStages[move.status] : null;
  const selected = selection?.key === selectionKey ? selection.name
    : incoming ? (entry.state === "received" ? "Photon" : "OpenAI")
    : moveStage ? (move?.status === "scanning" ? "smol Machines" : "Notte") : currentSponsor;
  const location = incoming || (replay && !entry?.workflow) ? "Your Home" : moveStage ? moveStage[1] : followMerchant ? (mission?.status === "completed" ? "Your Vault" : "Gym") : state.location;
  const activeSpace = spaces.find(space => space.name === location)!;
  const activeLabel = replay && !record && !incoming ? "Opening Request" : incoming ? (entry.state === "received" ? "Message Received" : "Routing Request") : replay && !entry?.workflow ? "Message Answered" : moveStage ? moveStage[0] : followMerchant && mission ? label(mission.current_action) : starting ? "Starting Scan" : state.title;
  const focusEvidence = () => {
    document.getElementById("live-savings-run")?.focus();
  };
  return (
    <section ref={panel} aria-label="Saving Board" className="panel board-panel" data-expanded={expanded}>
      <div className="section-heading">
        <h1>Saving Board</h1>{data?.demo_auto_approve && <span className="approval-flag">Demo Auto-Approval On</span>}
      </div>
      <MessageFeed detail={record} entries={entries} selected={pinned} choose={setPinned} />
      <div className="board-flow">
        <div role="status"><b>{activeLabel}</b><p>{incoming || (replay && !entry?.workflow) ? entry?.content : moveStage ? moveStage[2] : followMerchant ? "Follow the Demo Fitness cancellation in Agent Missions." : state.detail}</p></div>
        <button className="primary" disabled={disabled || starting || Boolean(run && !run.finished_at)} onClick={async () => {
          setPinned(null);
          setStarting(true);
          try { await start(); } finally { setStarting(false); }
        }}>{starting ? "Starting Scan" : run && !run.finished_at ? "Scan In Progress" : "Save Me Money"}</button>
        <button className="quiet board-expand" aria-pressed={expanded} onClick={() => void toggleFullScreen()}>
          {expanded ? <Minimize2 size={16} /> : <Maximize2 size={16} />}{expanded ? "Exit Full Screen" : "Full Screen"}
        </button>
      </div>
      <div className="board-layout">
        <div className="frame"><div className="board"><div className="meadow">
          <BoardTerrain pieces={pieces} landmarks={landmarks} point={[activeSpace.point[0]+2, activeSpace.point[1]+6]} mobilePoint={[activeSpace.point[2]+4, activeSpace.point[3]+5]} reduced={reduced} />
          <svg className="map-paths" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            {[0, 2].map(offset => <g key={offset} className={offset ? "phone-path" : "wide-path"}>
              <polygon points={spaces.map(s => s.point.slice(offset,offset+2).join(",")).join(" ")} />
              <polyline points={stops.map(p => p.slice(offset,offset+2).join(",")).join(" ")} />
            </g>)}
          </svg>
          {spaces.map(({name, icon: Icon, point}) => <button key={name} className="map-place" style={position(point)}
            data-piece={pieces.find(piece => piece.category === name)?.phase}
            aria-label={name} aria-current={name === location ? "location" : undefined}
            onClick={() => name === "Opportunity Hub" && run ? focusEvidence() : select(name)}>
            <Icon size={20} aria-hidden="true"/><span>{name}</span>
          </button>)}
          {sponsors.map(({ name, icon: Icon }, i) => {
            const step = !moveStage && run?.steps.find(item => item.sponsor === name);
            return <button className="map-stop" data-live={incoming ? name === (entry.state === "received" ? "Photon" : "OpenAI") : step && step.status === "running"} key={name} style={position(stops[i])} aria-pressed={selected === name}
              aria-label={name + " · " + (step ? labels[step.status] : "Ready")} aria-controls="live-savings-run"
              onClick={() => { chooseSponsor(name); if (window.matchMedia("(max-width: 760px)").matches) focusEvidence(); }}>
              <Icon size={16} aria-hidden="true"/><span>{name}</span></button>;
          })}
        </div></div></div>
        <aside className="map-inspector" aria-label="Run Details">
          <div className="map-legend"><span>Destinations</span><span>Sponsor Technologies</span></div>
          {pieces.length > 0 && <section className="explorer-inventory" aria-label="Explorer Inventory" aria-live="polite">
            {(["carrying", "pocketed"] as const).map(phase => {
              const items = pieces.filter(piece => piece.phase === phase);
              return items.length > 0 && <div key={phase}><b>{phase === "carrying" ? "In Hand" : "In Sash"}</b>
                <ul>{items.map(piece => <li key={piece.key}>{piece.name}</li>)}</ul></div>;
            })}
          </section>}
          {logError && <p role="status">Waiting to reconnect to the activity log.</p>}
          {record && entry && <OperationLog entry={entry} detail={record} sponsor={selected} />}
          <SavingsActivity run={moveStage ? null : run} move={moveStage ? move : null} selected={selected} select={chooseSponsor} />
          {!replay && <MerchantView frames={data?.cancellation_frames ?? []} active={mission?.status === "executing" ||
            move?.status === "executing" || move?.status === "enrolling"} />}
      {move && moveStage && move.checked > 0 && <details open className="board-details">
        <summary>Old Bills Reviewed · {move.checked} Transactions</summary>
        <p>{move.executor} reviewed the ledger for the move{move.city ? " to " + move.city : ""}.</p>
        <ul>{move.services.map(s => <li key={s.account + s.merchant}><b>{s.merchant}</b> · {s.charges} charges · {
          s.kind === "portable" ? "Keep across move" : s.kind === "review" ? "Separate review" : "Old home service"
        }</li>)}</ul>
      </details>}
        </aside>
      </div>
    </section>
  );
}
