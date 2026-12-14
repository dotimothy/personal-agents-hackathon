import type { Metadata } from "next";
import { pitchDownloadUrl } from "../../lib/showcase-paths";
import { AtlasHeader } from "../project/atlas-header";
import { Download } from "lucide-react";
import "../project/project.css";
import { PitchViewer } from "./pitch-viewer";
import "./pitch.css";

export const metadata: Metadata = {
  title: "Pitch Deck · Recoup",
  description:
    "Explore how a WhatsApp request becomes verified savings on Recoup’s Saving Board.",
};

export default function PitchPage() {
  return (
    <main className="map-site">
      <AtlasHeader />
      <div className="atlas-body">
        <section className="atlas-heading">
          <div>
            <h1>Pitch Deck</h1>
            <p>
              Explore the sponsor stops, merchant checks and results from the
              recorded run.
            </p>
          </div>
          <a
            className="atlas-action"
            href={pitchDownloadUrl}
            download="Recoup - The Saving Board.pptx"
          >
            <Download size={17} />
            PowerPoint
          </a>
        </section>
        <div className="atlas-deck">
          <PitchViewer />
        </div>
      </div>
    </main>
  );
}
