import { useCallback, useEffect, useRef } from "react";
import { recoupSlogan } from "../lib/brand";

export function DemoSplash({ reduced, restarting = false }: { reduced: boolean; restarting?: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const exit = useRef<Animation | null>(null);
  const dismiss = useCallback(() => {
    const element = dialog.current;
    if (!element?.open || exit.current) return;
    if (element.dataset.reducedMotion === "true") {
      element.close();
      return;
    }
    const fade = element.animate([{ opacity: 1 }, { opacity: 0 }], {
      duration: 320,
      easing: "ease-in-out",
      fill: "forwards",
    });
    exit.current = fade;
    fade.onfinish = () => {
      element.close();
      fade.cancel();
      exit.current = null;
    };
  }, []);
  useEffect(() => {
    const element = dialog.current;
    if (!element || (!restarting && new URLSearchParams(location.search).has("view"))) return;
    element.showModal();
    const timeout = restarting ? undefined : window.setTimeout(dismiss, 3000);
    return () => {
      window.clearTimeout(timeout);
      exit.current?.cancel();
      exit.current = null;
      element.close();
    };
  }, [dismiss, restarting]);
  return (
    <dialog ref={dialog} className="demo-splash" aria-label={restarting ? "Restarting Demo" : "Welcome To Recoup"}
      data-reduced-motion={reduced} onCancel={(event) => {
        event.preventDefault();
        if (!restarting) dismiss();
      }}>
      <div className="splash-art">
        <img src="/recoup-gold-sash.webp" fetchPriority="high" width="760" height="760"
          alt="Recoup’s explorer pours a cascade of gold coins into the pouch on his sash." />
        <div className="splash-pour" aria-hidden="true">
          <span className="splash-coin" />
          <span className="splash-coin" />
          <span className="splash-coin" />
          <span className="splash-coin" />
          <span className="splash-gleam" />
        </div>
      </div>
      <strong>Recoup.</strong>
      {restarting ? <p className="splash-restart-status" role="status">Restarting Demo…</p>
        : <>
          <p className="splash-slogan">{recoupSlogan}</p>
          <button type="button" className="primary" onClick={dismiss}>Enter Saving Board</button>
        </>}
    </dialog>
  );
}
