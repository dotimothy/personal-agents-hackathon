import Link from "next/link";
import { showcaseAsset } from "../../lib/showcase-paths";
import "./project.css";

export const metadata = { title: "Recoup | Personal Finance Agent", description: "Follow a WhatsApp request from a recurring charge to a verified merchant receipt." };
const repo = "https://github.com/dotimothy/personal-agents-hackathon";

export default function ProjectPage() {
  return <main className="recoup-project">
    <header><a className="wordmark" href="#overview">Recoup<span>.</span></a>
      <nav aria-label="Project"><a href="#workflow">How It Works</a><Link href="/pitch">Pitch Deck</Link><a href={repo}>GitHub ↗</a></nav>
    </header>
    <section id="overview" className="project-hero"><div><h1>Put Your Bills<br/>Under Review.</h1>
      <p>Text Recoup “save me money.” Your agent checks recurring charges, compares offers, and follows up with merchants. Watch each decision unfold on the Saving Board.</p>
      <div className="project-links"><Link className="watch" href="/video">▶ Watch the Demo</Link><Link href="/pitch">Explore the Pitch →</Link></div>
    </div><img src={showcaseAsset("/recoup-gold-sash.webp")} width="760" height="760" alt="Recoup’s explorer collecting gold coins in a sash" /></section>
    <section id="workflow"><h2>From Message to Merchant Receipt</h2>
      <div className="project-steps"><article><h3>Read the Request</h3><p>Photon brings a WhatsApp message into the conversation. OpenAI interprets the request, and smol Machines checks the demo ledger for recurring bills.</p></article>
      <article><h3>Check the Terms</h3><p>For a cancellation, the agent checks the account, price and fees. Notte opens the controlled merchant portal so you can follow the action on the board.</p></article>
      <article><h3>Verify the Outcome</h3><p>A separate merchant read confirms the change. TraceRoot records workflow timings, and the board distinguishes posted refunds from projected savings.</p></article></div>
      <figure><img loading="lazy" src={showcaseAsset("/showcase/saving-board.webp")} alt="The Saving Board with merchant landmarks, sponsor stops and a live run inspector" /><figcaption>The Saving Board tracks requests across merchants and sponsor services.</figcaption></figure>
    </section>
    <section className="project-results"><h2>What Recoup Counts</h2><div><p><strong>$125</strong>One-time demo refund posted for a John Summit ticket.</p><p><strong>$600/year</strong>Projected savings after a verified $50/month gym cancellation.</p></div></section>
    <footer><div><b>Built by Timothy Do and Scarlet Zhan</b><p>Personal Agents Hackathon · Synthetic accounts and merchant records</p></div><a href={repo + "#run-locally"}>Run Recoup Locally ↗</a></footer>
  </main>;
}
