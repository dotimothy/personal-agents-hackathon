import { Download } from "lucide-react";
import { showcaseAsset } from "../../lib/showcase-paths";
import { AtlasHeader } from "../project/atlas-header";
import { DemoPlayer } from "./demo-player";
import "../project/project.css";

const demoVideo = showcaseAsset("/showcase/recoup-demo.mp4");
export const metadata = {
  title: "The Board Run | Recoup",
  description:
    "Follow a one-minute journey from a WhatsApp message to a verified merchant receipt.",
};
export default function VideoPage() {
  return (
    <main className="map-site">
      <AtlasHeader />
      <div className="atlas-body">
        <section className="atlas-heading">
          <div>
            <h1>The Board Run</h1>
            <p>
              One minute on the Saving Board, from the first WhatsApp message to
              the merchant’s receipt.
            </p>
          </div>
          <a
            className="atlas-action"
            download="Recoup - The Board Run.mp4"
            href={demoVideo}
          >
            <Download size={17} />
            Download MP4
          </a>
        </section>
        <DemoPlayer src={demoVideo} />
      </div>
    </main>
  );
}
