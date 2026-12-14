"use client";
import { useRef, useState } from "react";
import {
  House,
  MessagesSquare,
  Landmark,
  Dumbbell,
  Activity,
  Vault,
} from "lucide-react";
import { showcaseAsset } from "../../lib/showcase-paths";

const chapters = [
  { title: "Your Home", time: 0, icon: House },
  { title: "WhatsApp", time: 6, icon: MessagesSquare },
  { title: "Bills", time: 22, icon: Landmark },
  { title: "Gym", time: 34, icon: Dumbbell },
  { title: "TraceRoot", time: 38, icon: Activity },
  { title: "Your Vault", time: 46, icon: Vault },
];
export function DemoPlayer({ src }: { src: string }) {
  const player = useRef<HTMLVideoElement>(null);
  const [time, setTime] = useState(0);
  return (
    <section className="atlas-film" aria-label="Recoup Demo">
      <video
        ref={player}
        controls
        playsInline
        preload="metadata"
        poster={showcaseAsset("/showcase/demo-poster.webp")}
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
        aria-label="Recoup Demo Video"
      >
        <source src={src} type="video/mp4" />
        <track
          kind="captions"
          srcLang="en"
          label="English"
          src={showcaseAsset("/showcase/board-run.vtt")}
        />
        <a href={src}>Open Demo Video</a>
      </video>
      <div className="film-route" role="group" aria-label="Video Chapters">
        {chapters.map(({ title, time: start, icon: Icon }, i) => (
          <button
            key={title}
            type="button"
            aria-current={
              time >= start && time < (chapters[i + 1]?.time ?? Infinity)
                ? "step"
                : undefined
            }
            onClick={() => {
              if (player.current) {
                player.current.currentTime = start;
                setTime(start);
              }
            }}
          >
            <Icon size={17} />
            <span>{title}</span>
            <small>0:{String(start).padStart(2, "0")}</small>
          </button>
        ))}
      </div>
    </section>
  );
}
