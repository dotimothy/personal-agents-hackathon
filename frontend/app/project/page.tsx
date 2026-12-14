import Link from "next/link";
import { Play } from "lucide-react";
import { AtlasHeader } from "./atlas-header";
import { BoardTour } from "./board-tour";
import "./project.css";

export const metadata = {
  title: "Recoup | The Saving Board",
  description:
    "Explore the Recoup game map, from a WhatsApp message to a verified merchant receipt.",
};
const repo = "https://github.com/dotimothy/personal-agents-hackathon";
export default function ProjectPage() {
  return (
    <main className="map-site">
      <AtlasHeader />
      <div className="atlas-body">
        <section className="atlas-heading">
          <div>
            <h1>The Saving Board</h1>
            <p>
              Follow your agent from “save me money” to a verified receipt.
              Select a stop to explore the run.
            </p>
          </div>
          <Link href="/video" className="atlas-action">
            <Play size={17} fill="currentColor" />
            Watch the Demo
          </Link>
        </section>
        <BoardTour />
        <section className="atlas-ledger">
          <h2>Inside the Demo Ledger</h2>
          <div>
            <article>
              <span>Refund Posted</span>
              <strong>$125</strong>
              <p>
                Nightline Tickets returned the John Summit ticket price to the
                original demo payment method.
              </p>
            </article>
            <article>
              <span>Gym Cancellation</span>
              <strong>
                $600<small> / year</small>
              </strong>
              <p>
                The merchant verified the end of a $50 monthly membership.
                Recoup records the projected annual savings.
              </p>
            </article>
            <article>
              <span>Internet Offer</span>
              <strong>
                $240<small> / year</small>
              </strong>
              <p>
                A comparable plan costs $20 less per month. The offer stays
                separate from confirmed savings.
              </p>
            </article>
          </div>
        </section>
        <footer className="atlas-footer">
          <p>
            Built by <b>Timothy Do</b> and <b>Scarlet Zhan</b>
            <br />
            Personal Agents Hackathon · Synthetic demo accounts
          </p>
          <a href={repo + "#run-locally"}>Run Recoup Locally ↗</a>
        </footer>
      </div>
    </main>
  );
}
