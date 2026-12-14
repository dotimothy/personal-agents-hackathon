import type { Metadata } from "next";
import { ShowcaseNav } from "../showcase-nav";
import { PitchViewer } from "./pitch-viewer";
import "./pitch.css";

export const metadata: Metadata = {
  title: "Pitch Deck · Recoup",
  description: "Explore how a WhatsApp request becomes verified savings on Recoup’s Saving Board.",
};

export default function PitchPage() {
  return (
    <main className="pitch-page">
      <ShowcaseNav current="/pitch" download={{ href: "/pitch/download", label: "PowerPoint", filename: "Recoup - The Saving Board.pptx" }} />
      <PitchViewer />
    </main>
  );
}
