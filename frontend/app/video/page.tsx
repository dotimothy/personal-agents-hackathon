import type { Metadata } from "next";
import { showcaseAsset } from "../../lib/showcase-paths";
import { ShowcaseNav } from "../showcase-nav";
import { DemoPlayer } from "./demo-player";
import "../pitch/pitch.css";

const demoVideo = showcaseAsset("/showcase/recoup-demo.mp4");

export const metadata: Metadata = {
  title: "Demo Video · Recoup",
  description: "Watch a one-minute run from WhatsApp through the Saving Board and its sponsor integrations.",
};

export default function VideoPage() {
  return (
    <main className="pitch-page">
      <ShowcaseNav current="/video" download={{ href: demoVideo, label: "MP4", filename: "Recoup - The Saving Board Demo.mp4" }} />
      <DemoPlayer src={demoVideo} />
    </main>
  );
}
