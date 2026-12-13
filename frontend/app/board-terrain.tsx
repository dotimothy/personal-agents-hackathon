import { Bolt, Dumbbell, Landmark } from "lucide-react";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import type { LandmarkPiece, mountTrailScene, TrailPoint } from "./savings-trail-scene";

export function BoardTerrain({ point, mobilePoint, reduced, landmarks, pieces }: {
  landmarks: number[][]; pieces: LandmarkPiece[]; point: TrailPoint; mobilePoint: TrailPoint; reduced: boolean;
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
        scene.current = mountTrailScene(el, landmarks);
        setReady(Boolean(scene.current));
      }
    }).catch(() => setReady(false));
    return () => { mounted = false; el.removeEventListener("webglcontextlost", lost); scene.current?.dispose(); };
  }, [landmarks]);
  useEffect(() => {
    const media = window.matchMedia("(max-width: 760px)");
    const move = () => { if (ready) scene.current?.move(media.matches ? mobilePoint : point, reduced); };
    move();
    media.addEventListener("change", move);
    return () => media.removeEventListener("change", move);
  }, [point, mobilePoint, reduced, ready]);
  useEffect(() => { if (ready) scene.current?.carry(pieces, reduced); }, [pieces, reduced, ready]);
  const explorerPosition = {
    "--x": point[0] + "%", "--y": point[1] + "%",
    "--mx": mobilePoint[0] + "%", "--my": mobilePoint[1] + "%",
  } as CSSProperties;
  return <><canvas ref={canvas} aria-hidden="true" />{!ready && <>
    <img className="explorer" data-reduced={reduced} style={explorerPosition} src="/recoup-saver.png" alt="" />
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
