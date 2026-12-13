import { motion } from "framer-motion";
import {
  BookOpen,
  Bolt,
  Compass,
  Dumbbell,
  Flag,
  Gift,
  House,
  Landmark,
  MapPin,
  Receipt,
  RotateCcw,
  ShoppingBag,
  Ticket,
  Vault,
} from "lucide-react";
import { label, type Mission } from "../lib/contracts";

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
export function Board({
  mission,
  reduced,
  select,
}: {
  mission?: Mission;
  reduced: boolean;
  select: (name: string) => void;
}) {
  const moving = ["queued", "executing", "verifying"].includes(
    mission?.status ?? "",
  );
  return (
    <section aria-label="Game Board" className="panel board-panel">
      <div className="section-heading">
        <h2>Game Board</h2>
        <span className="board-symbol">
          <Compass size={20} />
        </span>
      </div>
      <div className="frame">
        <div className="board">
          {spaces.map(({ name, icon: Icon, color, row, col }) => (
            <button
              key={name}
              onClick={() => select(name)}
              className={"tile " + color}
              style={{ gridRow: row, gridColumn: col }}
              aria-label={name}
            >
              <span className="tile-band" />
              <Icon aria-hidden="true" />
              <span>{name}</span>
              {name === "Gym" && mission && <span className="tile-dot" />}
            </button>
          ))}
          <div className="meadow">
            <svg
              className="landscape"
              viewBox="0 0 300 300"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <defs>
                <pattern
                  id="contours"
                  width="60"
                  height="34"
                  patternUnits="userSpaceOnUse"
                  patternTransform="rotate(-24)"
                >
                  <path
                    d="M0 12q15-8 30 0t30 0"
                    fill="none"
                    stroke="#b6d1b4"
                    strokeWidth="1"
                  />
                </pattern>
                <g id="pine">
                  <path
                    d="m0 -18 -8 16h4l-7 10h22l-7-10h4z"
                    fill="#9ab99a"
                    stroke="#719276"
                  />
                  <path d="M0 6v8" stroke="#719276" strokeWidth="3" />
                </g>
              </defs>
              <path fill="url(#contours)" d="M0 0h300v300H0z" />
              <path
                d="M-10 208q35-76 75-68t46-62q5-37 45-46t79-53"
                fill="none"
                stroke="#f6ebbd"
                strokeWidth="12"
              />
              <path
                d="M-10 208q35-76 75-68t46-62q5-37 45-46t79-53"
                fill="none"
                stroke="#ab9563"
                strokeDasharray="3 5"
              />
              <g>
                <use href="#pine" x="26" y="57" />
                <use href="#pine" x="41" y="64" />
                <use href="#pine" x="48" y="45" />
                <use href="#pine" x="260" y="228" />
                <use href="#pine" x="276" y="216" />
                <use href="#pine" x="278" y="246" />
                <use href="#pine" x="32" y="267" />
              </g>
              <path
                d="m225 63 18-31 19 31zm22 0 14-24 17 24z"
                fill="#c2d4ae"
                stroke="#96ad8c"
              />
            </svg>
            <motion.img
              className="explorer"
              src="/explorer.svg"
              alt="Recoup’s adventurer"
              animate={
                moving && !reduced
                  ? { y: [0, -4, 0], rotate: [-2, 2, -2] }
                  : { y: 0, rotate: 0 }
              }
              transition={{
                duration: 0.8,
                repeat: moving && !reduced ? Infinity : 0,
              }}
            />
            <strong>Recoup.</strong>
            <span className="agent-state">
              <MapPin size={12} />
              {mission ? label(mission.current_action) : "Your Home"}
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
