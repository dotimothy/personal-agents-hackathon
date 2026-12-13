import { useEffect, useRef, useState } from "react";
import type { mountTrailScene, TrailPoint } from "./savings-trail-scene";

export function BoardTerrain({ point, reduced }: { point: TrailPoint; reduced: boolean }) {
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
        scene.current = mountTrailScene(el);
        setReady(Boolean(scene.current));
      }
    }).catch(() => setReady(false));
    return () => { mounted = false; el.removeEventListener("webglcontextlost", lost); scene.current?.dispose(); };
  }, []);
  useEffect(() => { if (ready) scene.current?.move(point, reduced); }, [point, reduced, ready]);
  return <><canvas ref={canvas} aria-hidden="true" />{!ready && <img className="explorer" src="/recoup-saver.png" alt="" />}</>;
}
