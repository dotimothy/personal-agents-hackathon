"use client";

import { useRef } from "react";
import { showcaseAsset } from "../../lib/showcase-paths";

const chapters = [
  { title: "WhatsApp Exchange", time: 6 },
  { title: "Sponsor Workflow", time: 14 },
  { title: "Savings Results", time: 46 },
];

export function DemoPlayer({ src }: { src: string }) {
  const player = useRef<HTMLVideoElement>(null);

  return (
    <section className="pitch-viewer showcase-video" aria-label="Recoup Demo">
      <video ref={player} controls playsInline preload="metadata" poster={showcaseAsset("/showcase/demo-poster.webp")} aria-label="Recoup Demo Video">
        <source src={src} type="video/mp4" />
        <a href={src}>Open Demo Video</a>
      </video>
      <div className="video-chapters" role="group" aria-label="Video Chapters">
        {chapters.map(({ title, time }) => (
          <button className="pitch-button" type="button" key={time} onClick={() => {
            // Land just past the crossfade so a paused player shows the selected chapter.
            if (player.current) player.current.currentTime = time + 0.25;
          }}>
            <span className="video-timestamp">0:{String(time).padStart(2, "0")}</span> {title}
          </button>
        ))}
      </div>
    </section>
  );
}
