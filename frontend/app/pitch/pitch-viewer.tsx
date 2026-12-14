"use client";

import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { ArrowLeft, ArrowRight, Map, Maximize, Minimize } from "lucide-react";
import { savingBoardUrl, showcaseAsset } from "../../lib/showcase-paths";

const slides = [
  { id: "intro", label: "Intro", title: "Recoup · The Saving Board",
    description: "A personal finance agent that finds and verifies savings." },
  { id: "whatsapp", label: "WhatsApp", title: "One WhatsApp Message Starts The Run",
    description: "You: “Save me money” · Recoup: “Demo Internet offers the same service for $69.99/month. Switching could save $240.00 a year.” Photon accepted the reply for sending." },
  { id: "sponsors", label: "Sponsors", title: "Five Sponsors Power The Route",
    description: "Choose a sponsor to see what it did during the recorded demo." },
  { id: "analysis", label: "Analysis", title: "See How Recoup Routed And Scanned",
    description: "OpenAI interpreted the request. smol Machines scanned 28 ledger entries in an isolated VM." },
  { id: "offer", label: "Offer", title: "Check The Offer Before Changing Plans",
    description: "An equivalent internet plan costs $69.99 per month instead of $89.99, for $240 in potential annual savings." },
  { id: "verification", label: "Verification", title: "Verify The Cancellation At The Merchant",
    description: "Notte submitted the demo gym cancellation. A separate browser visit verified it, for $600 in estimated annual savings." },
  { id: "evidence", label: "Evidence", title: "Inspect The Work Behind The Savings",
    description: "TraceRoot records workflow spans. Open the Saving Board to explore the evidence behind each step." },
  { id: "benchmarks", label: "Benchmarks", title: "Sponsor Benchmarks",
    description: "Eight recorded WhatsApp savings scans had a median background time of 2.80 seconds. Photon accepted 8 of 8 replies for sending. Median timings were 2.55 seconds for OpenAI routing, 0.33 seconds for smol ledger analysis, and 2.22 seconds for Notte’s offer lookup. Both scan steps recorded TraceRoot spans in all eight runs. Email used the local simulator, so Primitive recorded zero provider runs." },
] as const;

type SlideId = (typeof slides)[number]["id"];
type Hotspot = { label: string; target: SlideId | "board"; bounds: [number, number, number, number] };

const sponsors: Hotspot[] = [
  { label: "Photon", target: "whatsapp", bounds: [84, 290, 190, 218] },
  { label: "OpenAI", target: "analysis", bounds: [305, 290, 190, 218] },
  { label: "smol Machines", target: "analysis", bounds: [534, 290, 212, 218] },
  { label: "Notte", target: "offer", bounds: [783, 290, 190, 218] },
  { label: "TraceRoot", target: "evidence", bounds: [1005, 290, 190, 218] },
];

const backToMap: Hotspot = { label: "Back To Sponsor Map", target: "sponsors", bounds: [815, 639, 192, 64] };
const hotspots: Record<SlideId, Hotspot[]> = {
  intro: [{ label: "Start With WhatsApp", target: "whatsapp", bounds: [73, 580, 243, 68] }],
  whatsapp: [{ label: "Explore The Sponsor Map", target: "sponsors", bounds: [962, 639, 246, 64] }],
  sponsors: [...sponsors, { label: "Continue The Walkthrough", target: "analysis", bounds: [966, 639, 242, 64] }],
  analysis: [backToMap, { label: "View The Offer", target: "offer", bounds: [1025, 639, 182, 64] }],
  offer: [backToMap, { label: "See Verification", target: "verification", bounds: [1025, 639, 182, 64] }],
  verification: [backToMap, { label: "Inspect The Run", target: "evidence", bounds: [1025, 639, 182, 64] }],
  evidence: [
    { label: "Open The Saving Board", target: "board", bounds: [72, 325, 466, 101] },
    { ...backToMap, bounds: [981, 639, 223, 64] },
  ],
  benchmarks: [],
};

function art(index: number) {
  return showcaseAsset(`/pitch/slide-${index + 1}.webp`);
}

function area([x, y, width, height]: Hotspot["bounds"]): CSSProperties {
  // Hotspots are measured against the 1280 × 720 PowerPoint export.
  return { left: `${x / 12.8}%`, top: `${y / 7.2}%`, width: `${width / 12.8}%`, height: `${height / 7.2}%` };
}

export function PitchViewer() {
  const [index, setIndex] = useState(0);
  const [direction, setDirection] = useState("none");
  const [reduced, setReduced] = useState(false);
  const [fullScreen, setFullScreen] = useState(false);
  const [canPresent, setCanPresent] = useState(false);
  const viewer = useRef<HTMLElement>(null);
  const touchStart = useRef<{ x: number; y: number } | null>(null);
  const slide = slides[index];

  useEffect(() => {
    function syncLocation() {
      const position = slides.findIndex(({ id }) => `#${id}` === window.location.hash);
      setDirection("none");
      setIndex(Math.max(0, position));
    }
    function syncFullScreen() {
      setFullScreen(document.fullscreenElement === viewer.current);
    }
    syncLocation();
    setReduced(localStorage.getItem("recoup-motion") === "reduce");
    setCanPresent(document.fullscreenEnabled);
    window.addEventListener("hashchange", syncLocation);
    window.addEventListener("popstate", syncLocation);
    document.addEventListener("fullscreenchange", syncFullScreen);
    return () => {
      window.removeEventListener("hashchange", syncLocation);
      window.removeEventListener("popstate", syncLocation);
      document.removeEventListener("fullscreenchange", syncFullScreen);
    };
  }, []);

  useEffect(() => {
    for (const neighbor of [index - 1, index + 1]) {
      if (neighbor >= 0 && neighbor < slides.length) new window.Image().src = art(neighbor);
    }
  }, [index]);

  const goTo = useCallback((next: number) => {
    if (next < 0 || next >= slides.length || next === index) return;
    setDirection(next > index ? "forward" : "backward");
    setIndex(next);
    window.history.pushState(null, "", `#${slides[next].id}`);
  }, [index]);

  useEffect(() => {
    const destinations: Record<string, number> = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: slides.length - 1 };
    function useSlideKey(event: KeyboardEvent) {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || !Object.hasOwn(destinations, event.key)) return;
      event.preventDefault();
      goTo(destinations[event.key]);
    }
    window.addEventListener("keydown", useSlideKey);
    return () => window.removeEventListener("keydown", useSlideKey);
  }, [goTo, index]);

  function select(id: SlideId) {
    goTo(slides.findIndex((item) => item.id === id));
  }

  async function toggleFullScreen() {
    try {
      if (document.fullscreenElement === viewer.current) await document.exitFullscreen();
      else await viewer.current?.requestFullscreen();
    } catch {
      setCanPresent(false);
    }
  }

  return (
    <section className="pitch-viewer" ref={viewer} aria-label="Slide Viewer" tabIndex={0}
      aria-keyshortcuts="ArrowLeft ArrowRight Home End" data-reduced={reduced}>
      <div className="pitch-stage" onTouchStart={(event) => {
        if (event.touches.length !== 1 || (event.target as HTMLElement).closest("button, a")) return;
        touchStart.current = { x: event.touches[0].clientX, y: event.touches[0].clientY };
      }} onTouchCancel={() => { touchStart.current = null; }} onTouchEnd={(event) => {
        const start = touchStart.current;
        touchStart.current = null;
        if (!start || event.touches.length) return;
        const { clientX, clientY } = event.changedTouches[0];
        const delta = clientX - start.x;
        if (Math.abs(delta) > 44 && Math.abs(delta) > Math.abs(clientY - start.y) * 1.5) {
          goTo(index + (delta < 0 ? 1 : -1));
        }
      }}>
        <div className="pitch-slide" key={slide.id} data-direction={direction}>
          <img src={art(index)} width={1280} height={720} alt="" draggable={false} />
          {hotspots[slide.id].map(({ label, target, bounds }) => target === "board" ? (
            <a key={label} className="pitch-hotspot" style={area(bounds)} href={savingBoardUrl} aria-label={label} />
          ) : (
            <button key={label} className="pitch-hotspot" style={area(bounds)} type="button" aria-label={label}
              onClick={() => {
                viewer.current?.focus({ preventScroll: true });
                select(target);
              }} />
          ))}
        </div>
      </div>

      <div className="pitch-controls">
        <div className="pitch-stepper" aria-label="Slide Navigation">
          <button className="pitch-button" type="button" aria-label="Previous Slide" disabled={index === 0}
            onClick={() => goTo(index - 1)}><ArrowLeft size={19} aria-hidden="true" /></button>
          <span className="pitch-count" aria-hidden="true">{index + 1} / {slides.length}</span>
          <button className="pitch-button" type="button" aria-label="Next Slide" disabled={index === slides.length - 1}
            onClick={() => goTo(index + 1)}><ArrowRight size={19} aria-hidden="true" /></button>
        </div>
        <div className="pitch-actions">
          <button className="pitch-button" type="button" onClick={() => select("sponsors")}
            aria-current={slide.id === "sponsors" ? "step" : undefined}>
            <Map size={18} aria-hidden="true" /><span>Sponsor Map</span>
          </button>
          {canPresent && <button className="pitch-button" type="button" onClick={toggleFullScreen}
            aria-label={fullScreen ? "Exit Full Screen" : "Present Full Screen"}>
            {fullScreen ? <Minimize size={18} aria-hidden="true" /> : <Maximize size={18} aria-hidden="true" />}
          </button>}
        </div>
      </div>

      <nav className="pitch-chapters" aria-label="Deck Sections">
        {slides.map(({ id, label }, position) => (
          <button key={id} type="button" aria-current={index === position ? "step" : undefined}
            onClick={() => goTo(position)}>{label}</button>
        ))}
      </nav>

      <div className="pitch-notes" aria-live="polite" aria-atomic="true">
        <h2>{slide.title}</h2>
        <p>{slide.description}</p>
      </div>
      {slide.id === "sponsors" && <div className="pitch-sponsors" role="group" aria-label="Sponsor Stops">
        {sponsors.map(({ label, target }) => target !== "board" && (
          <button type="button" key={label} className="pitch-button" onClick={() => {
            viewer.current?.focus({ preventScroll: true });
            select(target);
          }}>{label}</button>
        ))}
      </div>}
    </section>
  );
}
