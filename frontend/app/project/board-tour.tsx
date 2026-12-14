"use client";

import { useState } from "react";
import {
  House,
  MessagesSquare,
  Brain,
  Landmark,
  Bolt,
  Dumbbell,
  Activity,
  Vault,
  ArrowLeft,
  ArrowRight,
} from "lucide-react";
import { showcaseAsset } from "../../lib/showcase-paths";

const stops = [
  {
    name: "Your Home",
    icon: House,
    x: 14,
    y: 22,
    title: "Text Your Agent",
    detail:
      "A single message starts the run. Recoup follows your request from the ledger to a merchant receipt.",
    label: "WhatsApp Request",
    value: "“Save me money”",
  },
  {
    name: "Photon",
    icon: MessagesSquare,
    x: 26,
    y: 38,
    title: "Receive the Message",
    detail:
      "Photon brings the linked WhatsApp conversation onto the board and carries the agent’s reply back to the same chat.",
    label: "Channel",
    value: "Linked WhatsApp chat",
  },
  {
    name: "OpenAI",
    icon: Brain,
    x: 48,
    y: 28,
    title: "Read the Intent",
    detail:
      "OpenAI interprets the message. A request to find savings starts a scan of the demo account.",
    label: "Requested Action",
    value: "Find savings",
  },
  {
    name: "Bills",
    icon: Landmark,
    x: 71,
    y: 20,
    title: "Scan Recurring Bills",
    detail:
      "An isolated smol Machines worker groups recurring charges and checks the ledger for eligible savings.",
    label: "Worker",
    value: "smol Machines",
  },
  {
    name: "Utilities",
    icon: Bolt,
    x: 81,
    y: 48,
    title: "Compare the Offer",
    detail:
      "Notte visits the merchant offer page to compare service terms. Switching plans would require a separate action.",
    label: "Monthly Internet Price",
    value: "$89.99 → $69.99",
  },
  {
    name: "Gym",
    icon: Dumbbell,
    x: 16,
    y: 60,
    title: "Verify Cancellation",
    detail:
      "After approval, the agent checks the fee and submits the cancellation. A separate browser visit verifies the merchant’s saved membership record.",
    label: "Merchant Receipt",
    value: "DEMO-GYM-0001",
  },
  {
    name: "TraceRoot",
    icon: Activity,
    x: 49,
    y: 63,
    title: "Inspect the Run",
    detail:
      "TraceRoot records timings for the scan and merchant checks. The run inspector connects each step to its evidence.",
    label: "Recorded Evidence",
    value: "Workflow spans",
  },
  {
    name: "Your Vault",
    icon: Vault,
    x: 72,
    y: 81,
    title: "Review the Savings",
    detail:
      "The verified gym cancellation projects $600 a year. The internet comparison identifies a separate $240 annual opportunity.",
    label: "Verified Gym Savings",
    value: "$600 / year",
  },
];
export function BoardTour() {
  const [active, setActive] = useState(0);
  const stop = stops[active];
  return (
    <section className="tour-frame" aria-label="Interactive Saving Board">
      <div className="tour-map">
        <img
          className="tour-terrain"
          src={showcaseAsset("/showcase/board-terrain.webp")}
          alt=""
        />
        <svg
          className="tour-trail"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <polyline points={stops.map((s) => s.x + "," + s.y).join(" ")} />
        </svg>
        {stops.map((s, i) => (
          <button
            type="button"
            key={s.name}
            className="tour-pin"
            aria-pressed={active === i}
            onClick={() => setActive(i)}
            style={{ left: s.x + "%", top: s.y + "%" }}
          >
            <i>
              <s.icon size={20} />
            </i>
            <span>{s.name}</span>
          </button>
        ))}
        <img
          className="tour-explorer"
          alt=""
          src={showcaseAsset("/recoup-saver.png")}
          style={{ left: stop.x + "%", top: stop.y + "%" }}
        />
      </div>
      <aside className="tour-note" aria-label="Selected Stop">
        <div className="tour-note-head">
          <stop.icon size={22} />
          <b>{stop.name}</b>
          <small>
            {active + 1} / {stops.length}
          </small>
        </div>
        <div className="tour-story" aria-live="polite">
          <h2>{stop.title}</h2>
          <p>{stop.detail}</p>
          <div className="tour-evidence">
            <small>{stop.label}</small>
            <strong>{stop.value}</strong>
          </div>
        </div>
        <div className="tour-controls">
          <button
            type="button"
            disabled={!active}
            onClick={() => setActive(active - 1)}
            aria-label="Previous Stop"
          >
            <ArrowLeft size={18} />
          </button>
          <button
            type="button"
            onClick={() => setActive((active + 1) % stops.length)}
          >
            {active === stops.length - 1 ? "Back to Start" : "Next Stop"}
            <ArrowRight size={18} />
          </button>
        </div>
      </aside>
    </section>
  );
}
