import { useEffect, useRef, useState } from "react";
import { MonitorPlay, X } from "lucide-react";
import { request, type BrowserSession } from "../lib/contracts";

export function BrowserViewer({ session: snapshot }: { session: BrowserSession | null }) {
  const [stream, setStream] = useState<BrowserSession | null>(null);
  // The faster viewer poll can briefly run ahead of the dashboard snapshot.
  const streamFrame = stream?.frames.at(-1)?.id ?? 0;
  const dashboardFrame = snapshot?.frames.at(-1)?.id ?? 0;
  const session = snapshot?.active && stream?.id === snapshot.id && streamFrame >= dashboardFrame ? stream : snapshot;
  const [open, setOpen] = useState(Boolean(session?.active));
  const [cursor, setCursor] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const lastSession = useRef(session?.id);
  const frames = session?.frames ?? [];
  const index = cursor === null ? frames.length - 1 : Math.min(cursor, frames.length - 1);
  const frame = frames[index];

  useEffect(() => {
    if (!session || lastSession.current === session.id) return;
    lastSession.current = session.id;
    setOpen(true);
    setCursor(session.active ? null : 0);
    setPlaying(!session.active);
  }, [session?.id]);
  useEffect(() => {
    if (!open || !session?.active) return;
    let watching = true;
    let timer: ReturnType<typeof setTimeout>;
    async function update() {
      try {
        const latest = await request<BrowserSession | null>("browser/live");
        if (watching) setStream(latest);
      } catch { /* The dashboard snapshot also carries the latest frame. */ }
      if (watching) timer = setTimeout(update, 250);
    }
    void update();
    return () => { watching = false; clearTimeout(timer); };
  }, [open, session?.id, session?.active]);
  const next = frames[index + 1];
  useEffect(() => {
    if (!playing || !frame) return;
    if (!next) { setPlaying(false); return; }
    const delay = Math.min(2000, Math.max(180, Date.parse(next.stamp) - Date.parse(frame.stamp)));
    const timer = setTimeout(() => setCursor(index + 1), delay);
    return () => clearTimeout(timer);
  }, [playing, frame?.id, next?.id, index]);

  if (!session) return null;
  return <section className="map-browser-viewer" aria-label="Browser Viewer">
    <button type="button" className="viewer-toggle" aria-expanded={open}
      onClick={() => { setOpen(!open); setPlaying(false); }}>
      <MonitorPlay size={17}/>{session.active ? "Watch Live Browser" : "Browser Replay"}{open && <X size={15}/>}
    </button>
    {open && <div className="viewer-body">
      <b>{session.provider} · {session.active && cursor === null ? "Live Browser" : "Recorded Browser"}</b>
      {frame ? <>
        <img src={'/api/browser/video/' + frame.id} alt={'Merchant page in the ' + session.provider + ' browser'} />
        <div className="viewer-controls">
          <button type="button" disabled={frames.length < 2} onClick={() => {
            if (playing) setPlaying(false);
            else { setCursor(index >= frames.length - 1 ? 0 : index); setPlaying(true); }
          }}>{playing ? "Pause" : "Play"}</button>
          <input aria-label="Browser Recording Position" type="range" min={0} max={frames.length-1} value={index}
            onChange={e => { setPlaying(false); setCursor(Number(e.target.value)); }}/>
          {session.active && cursor !== null && <button onClick={() => { setPlaying(false); setCursor(null); }}>Go Live</button>}
        </div>
      </> : <p>{session.active ? "Waiting for the first browser frame…" : "No video frames were captured."}</p>}
    </div>}
  </section>;
}
