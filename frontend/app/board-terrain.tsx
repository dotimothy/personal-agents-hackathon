import { Bolt, Dumbbell, Landmark } from "lucide-react";
import { useEffect, useEffectEvent, useRef, useState, type CSSProperties } from "react";
import type { LandmarkPiece, mountTrailScene, TrailPoint } from "./savings-trail-scene";

export function BoardTerrain({ point, mobilePoint, reduced, landmarks, pieces, inventoryReady, speech, visit, onArrival }: {
  inventoryReady: boolean; speech: string; landmarks: number[][]; pieces: LandmarkPiece[]; point: TrailPoint; mobilePoint: TrailPoint; reduced: boolean;
  visit: number | null; onArrival: (visit: number) => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const bubble = useRef<HTMLDivElement>(null);
  const fallback = useRef<HTMLImageElement>(null);
  const scene = useRef<ReturnType<typeof mountTrailScene>>(undefined);
  const [sceneAvailable, setSceneAvailable] = useState(false);
  const [ready, setReady] = useState(false);
  const finishVisit = useEffectEvent(onArrival);
  const [x, y] = point;
  const [mobileX, mobileY] = mobilePoint;
  useEffect(() => {
    let mounted = true;
    const el = canvas.current;
    if (!el) return;
    const lost = () => setSceneAvailable(false);
    el.addEventListener("webglcontextlost", lost);
    void import("./savings-trail-scene").then(({ mountTrailScene }) => {
      if (mounted) {
        scene.current = mountTrailScene(el, landmarks, (x, y) => {
          const anchor = bubble.current;
          if (!anchor) return;
          anchor.style.setProperty("--head-x", x + "%");
          anchor.style.setProperty("--head-y", y + "%");
          anchor.dataset.side = x > 50 ? "left" : "right";
        });
        setSceneAvailable(Boolean(scene.current));
      }
    }).catch(() => { if (mounted) setSceneAvailable(false); });
    return () => { mounted = false; el.removeEventListener("webglcontextlost", lost); scene.current?.dispose(); };
  }, [landmarks]);
  useEffect(() => {
    // Keep a walk that started on the flat map there until arrival.
    if (!sceneAvailable || visit === null) setReady(sceneAvailable);
  }, [sceneAvailable, visit]);
  useEffect(() => {
    const media = window.matchMedia("(max-width: 760px)");
    let revision = 0;
    const move = () => {
      const current = ++revision;
      const arrived = visit === null ? undefined : () => {
        if (current === revision) finishVisit(visit);
      };
      if (ready && scene.current) {
        scene.current.move(media.matches ? [mobileX, mobileY] : [x, y], reduced, arrived);
      } else if (arrived) {
        const image = fallback.current;
        // Commit the new position styles before reading any running transitions.
        image?.getBoundingClientRect();
        const transitions = reduced ? [] : image?.getAnimations().filter(animation =>
          "transitionProperty" in animation &&
            (animation.transitionProperty === "left" || animation.transitionProperty === "top")
        ) ?? [];
        void Promise.allSettled(transitions.map(transition => transition.finished)).then(arrived);
      }
    };
    move();
    media.addEventListener("change", move);
    return () => {
      revision++;
      media.removeEventListener("change", move);
    };
  }, [x, y, mobileX, mobileY, visit, reduced, ready]);
  useEffect(() => { if (ready && inventoryReady) scene.current?.carry(pieces, reduced); }, [pieces, reduced, ready, inventoryReady]);
  const explorerPosition = {
    "--x": point[0] + "%", "--y": point[1] + "%",
    "--mx": mobilePoint[0] + "%", "--my": mobilePoint[1] + "%",
  } as CSSProperties;
  return <><canvas ref={canvas} aria-hidden="true" />{!ready && <>
    <img className="explorer" ref={fallback} data-reduced={reduced} style={explorerPosition} src="/recoup-saver.png" alt="" />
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
  </>}
    <div ref={bubble} className="explorer-speech" style={explorerPosition} data-scene={ready}
      data-right={point[0] > 50} data-mobile-right={mobilePoint[0] > 50} data-reduced={reduced}
      aria-hidden="true"><span>{speech}</span></div>
  </>;
}
