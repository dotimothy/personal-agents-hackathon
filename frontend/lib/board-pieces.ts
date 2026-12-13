import type { Mission } from "./contracts";
import type { MovePlan } from "./move-state";

export interface BoardPiece {
  key: string;
  name: string;
  category: string;
  phase: "carrying" | "pocketed";
}

export function cancellationPieces(mission?: Mission, move?: MovePlan | null): BoardPiece[] {
  const pieces: BoardPiece[] = [];
  if (mission && ["discovered", "researching", "awaiting_approval", "queued", "executing",
      "verifying", "paused", "completed"].includes(mission.status)) {
    pieces.push({ key: mission.id, name: mission.merchant, category: "Gym",
      phase: mission.status === "completed" ? "pocketed" : "carrying" });
  }
  if (move && !["scanning", "no_services", "declined"].includes(move.status)) {
    const verified = ["old_cancelled", "enrollment_queued", "enrolling", "completed"].includes(move.status)
      || move.timeline?.some(event => event.status === "old_cancelled");
    for (const service of move.services) {
      if (service.kind !== "internet" && service.kind !== "electricity") continue;
      pieces.push({ key: [move.plan_number ?? move.date, service.account, service.merchant].join("/"),
        name: service.merchant, category: service.kind === "internet" ? "Bills" : "Utility Center",
        phase: verified ? "pocketed" : "carrying" });
    }
  }
  return pieces;
}
