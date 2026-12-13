import { useState } from "react";
import { BoardTerrain } from "./board-terrain";
import { SavingsActivity } from "./savings-activity";
import { moveStages } from "../lib/move-state";
import { boardState } from "../lib/board-state";
import "./board-flow.css";
import {
  BookOpen,
  Bolt,
  Compass,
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
import { label, type Mission, type Dashboard } from "../lib/contracts";

const spaces = [
  { name: "Your Home", icon: House, color: "gold", row: 1, col: 1 },
  { name: "Subscriptions", icon: Receipt, color: "mint", row: 1, col: 2 },
  { name: "Bills", icon: Landmark, color: "blue", row: 1, col: 3 },
  { name: "Refunds", icon: RotateCcw, color: "gold", row: 1, col: 4 },
  { name: "Utility Center", icon: Bolt, color: "blue", row: 2, col: 4 },
  { name: "Training Center", icon: BookOpen, color: "coral", row: 3, col: 4 },
  { name: "Rewards Center", icon: Gift, color: "gold", row: 4, col: 4 },
  { name: "Opportunity Hub", icon: Flag, color: "coral", row: 4, col: 3 },
  { name: "Free Trials", icon: Ticket, color: "mint", row: 4, col: 2 },
  { name: "Your Vault", icon: Vault, color: "gold", row: 4, col: 1 },
  {
    name: "Shopping District",
    icon: ShoppingBag,
    color: "lilac",
    row: 3,
    col: 1,
  },
  { name: "Gym", icon: Dumbbell, color: "mint", row: 2, col: 1 },
];
export function Board({ mission, data, disabled, start, reduced, select }: {
  mission?: Mission; data: Dashboard | null; disabled: boolean; start: () => Promise<void>;
  reduced: boolean; select: (name: string) => void;
}) {
  const [starting, setStarting] = useState(false);
  const invitation = data?.demo_invitation ?? null;
  const run = invitation ? null : data?.savings_run ?? null;
  const state = boardState(run, invitation);
  const merchantActive = mission && ["queued", "executing", "verifying"].includes(mission.status);
  const recentOutcome = mission && run?.finished_at && ["completed", "paused", "rejected"].includes(mission.status)
    && Date.parse(mission.updated_at) >= Date.parse(run.finished_at);
  const followMerchant = merchantActive || (!invitation && recentOutcome);
  const move = data?.move_plan;
  const moveStage = move && !invitation && (!run || move.updated_at >= run.started_at) &&
    (!followMerchant || !mission || move.updated_at >= mission.updated_at) ? moveStages[move.status] : null;
  const location = moveStage ? moveStage[1] : followMerchant ? (mission?.status === "completed" ? "Your Vault" : "Gym") : state.location;
  const activeSpace = spaces.find(space => space.name === location)!;
  const activeLabel = moveStage ? moveStage[0] : followMerchant && mission ? label(mission.current_action) : starting ? "Starting Scan" : state.title;
  const focusEvidence = () => {
    const details = document.querySelector<HTMLDetailsElement>("#sponsor-details");
    if (details) details.open = true;
    document.getElementById("live-savings-run")?.focus();
  };
  return (
    <section aria-label="Game Board" className="panel board-panel">
      <div className="section-heading">
        <h2>Game Board</h2>
        <span className="board-symbol">
          <Compass size={20} />
        </span>
      </div>
      <div className="board-flow">
        <div role="status"><b>{activeLabel}</b><p>{moveStage ? moveStage[2] : followMerchant ? "Follow the Demo Fitness cancellation in Agent Missions." : state.detail}</p></div>
        <button className="primary" disabled={disabled || starting || Boolean(run && !run.finished_at)} onClick={async () => {
          setStarting(true);
          try { await start(); } finally { setStarting(false); }
        }}>{starting ? "Starting Scan" : run && !run.finished_at ? "Scan In Progress" : "Save Me Money"}</button>
      </div>
      <div className="frame">
        <div className="board">
          {spaces.map(({ name, icon: Icon, color, row, col }) => (
            <button
              key={name}
              onClick={() => name === "Opportunity Hub" && run ? focusEvidence() : select(name)}
              className={"tile " + color}
              style={{ gridRow: row, gridColumn: col }}
              aria-label={name}
              aria-current={name === location ? "location" : undefined}
            >
              <span className="tile-band" />
              <Icon aria-hidden="true" />
              <span>{name}</span>
              {name === location && <span className="tile-dot" aria-hidden="true" />}
            </button>
          ))}
          <div className="meadow">
            <BoardTerrain point={[19 + (activeSpace.col - 1) * 20, 26 + (activeSpace.row - 1) * 16]} reduced={reduced} />
            <strong className="board-caption">{location}</strong>
          </div>
        </div>
      </div>
      {move && moveStage && move.checked > 0 && <details className="board-details">
        <summary>Old Bills Reviewed · {move.checked} Transactions</summary>
        <p>{move.executor} reviewed the ledger for the move{move.city ? " to " + move.city : ""}.</p>
        <ul>{move.services.map(s => <li key={s.account + s.merchant}><b>{s.merchant}</b> · {s.charges} charges · {
          s.kind === "portable" ? "Keep across move" : s.kind === "review" ? "Separate review" : "Old home service"
        }</li>)}</ul>
      </details>}
      <details className="board-details" id="sponsor-details">
        <summary>Live Run And Sponsor Evidence</summary>
        <SavingsActivity key={run?.id ?? 0} run={run} />
      </details>
    </section>
  );
}
