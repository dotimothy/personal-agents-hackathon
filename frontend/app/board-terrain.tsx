import { Bolt, Dumbbell, Landmark } from "lucide-react";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import type { LandmarkPiece, mountTrailScene } from "./savings-trail-scene";

import { planWalk, routePosition } from "../lib/trail-walk";

export function BoardTerrain({ stop, visit, onArrive, reduced, landmarks, pieces }: {
  landmarks: number[][]; pieces: LandmarkPiece[]; stop: number; visit: string | null; onArrive: () => void; reduced: boolean;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<ReturnType<typeof mountTrailScene>>(undefined);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    let mounted = true;
    const el = canvas.current;
    if (!el) return;
    const lost = () => setReady(false);
    el.addEventListener("webglcontextlost", lost);
    void import("./savings-trail-scene").then(({ mountTrailScene }) => {
      if (mounted) {
        scene.current = mountTrailScene(el, landmarks, progress.current);
        setReady(Boolean(scene.current));
      }
    }).catch(() => setReady(false));
    return () => { mounted = false; el.removeEventListener("webglcontextlost", lost); scene.current?.dispose(); };
  }, [landmarks]);
  const sprite = useRef<HTMLImageElement>(null);
  const progress = useRef(stop);
  const arrival = useRef(onArrive);
  useEffect(() => { arrival.current = onArrive; }, [onArrive]);
  useEffect(() => {

    if (ready) {
      scene.current?.move(stop, reduced, () => arrival.current());
      return;
    }
    const walk = planWalk(progress.current, stop, landmarks.length, performance.now());
    let frame = 0;
    function draw(now: number) {
      const t = reduced ? 1 : Math.min(1, (now - walk.started) / Math.max(1, walk.duration));
      progress.current = walk.from + (walk.to - walk.from) * t;
      const [x, y] = routePosition(landmarks, progress.current, false);
      const [mx, my] = routePosition(landmarks, progress.current, true);
      const style = sprite.current?.style;
      style?.setProperty("--x", x + "%");
      style?.setProperty("--y", y + "%");
      style?.setProperty("--mx", mx + "%");
      style?.setProperty("--my", my + "%");
      if (t < 1) frame = requestAnimationFrame(draw);
      else arrival.current();
    }
    draw(performance.now());
    return () => cancelAnimationFrame(frame);
  }, [landmarks, stop, reduced, ready, visit]);
  useEffect(() => { if (ready) scene.current?.carry(pieces, reduced); }, [pieces, reduced, ready]);
  const [x,y,mx,my] = landmarks[stop];
  const explorerPosition = {
    "--x": x + "%", "--y": y + "%",
    "--mx": mx + "%", "--my": my + "%",
  } as CSSProperties;
  return <><canvas ref={canvas} aria-hidden="true" />{!ready && <>
    <img ref={sprite} className="explorer" data-reduced={reduced} style={explorerPosition} src="/recoup-saver.png" alt="" />
    {pieces.map((piece, index) => {
      const origin = landmarks[piece.landmark];
      const Icon = piece.category === "Gym" ? Dumbbell : piece.category === "Bills" ? Landmark : Bolt;
      return <span key={piece.key} aria-hidden="true" className="fallback-piece"
        data-phase={piece.phase} data-reduced={reduced} style={{
          ...explorerPosition, "--offset": Math.min(index, 2) * 9 + "px",
          "--from-x": origin[0] + "%", "--from-y": origin[1] + "%",
          "--from-mx": origin[2] + "%", "--from-my": origin[3] + "%",
        } as CSSProperties}><Icon size={13}/></span>;
    })}
  </>}</>;
}
