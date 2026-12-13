import { useEffect, useRef } from "react";
import "./board-overview.css";

export function BoardOverview({ reduced }: { reduced: boolean }) {
  const cover = useRef<HTMLElement>(null);
  useEffect(() => {
    const element = cover.current;
    const board = document.getElementById("playable-board");
    if (!element || !board) return;
    const draw = () => {
      frame = 0;
      const header = document.querySelector(".site-masthead")?.clientHeight ?? 0;
      const top = element.getBoundingClientRect().top;
      const distance = Math.max(0, header - top);
      const travel = element.offsetHeight;
      const progress = Math.min(1, distance / Math.max(1, travel));
      element.style.setProperty("--intro-offset", Math.min(travel, distance) + "px");
      element.style.opacity = String(Math.max(0, 1 - progress * 1.5));
      element.inert = progress > 0.67;
      board.style.setProperty("--arrival-offset", Math.min(0, distance - travel) + "px");
      board.style.setProperty("--arrival-scale", String(reduced ? 1 : 0.78 + progress * 0.22));
      board.style.setProperty("--marker-opacity", String(Math.max(0, (progress - 0.42) / 0.58)));
      board.inert = progress < 0.67;
      board.toggleAttribute("data-arriving", progress < 0.999);
    };
    let frame = 0;
    const schedule = () => { if (!frame) frame = requestAnimationFrame(draw); };
    draw();
    window.addEventListener("scroll", schedule, {passive:true});
    window.addEventListener("resize", schedule);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      board.inert = false;
      board.removeAttribute("data-arriving");
    };
  }, [reduced]);
  return <section ref={cover} className="board-overview board-cover" aria-label="Saving Board Overview">
    <div className="overview-pin">

      <article><small>Recoup · Savings Explorer</small><h2>Explore The <em>Saving Board.</em></h2>
        <p>Follow the explorer to review missions, compare cards, and see your verified savings.</p>
        <a href="#playable-board" onClick={e => { e.preventDefault(); document.getElementById("chapter-saving-board")?.scrollIntoView({behavior: reduced ? "instant" : "smooth"}); }}>Open Saving Board ↓</a>
      </article>
      <div className="overview-foot">Saving Board Overview <span>Scroll To Explore ↓</span></div>
    </div>
  </section>;
}
