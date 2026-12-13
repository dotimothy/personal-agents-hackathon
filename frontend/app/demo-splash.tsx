import { useEffect, useRef } from "react";

export function DemoSplash({ reduced }: { reduced: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    if (!element || new URLSearchParams(location.search).has("view")) return;
    element.showModal();
    const timeout = window.setTimeout(() => element.close(), 3000);
    return () => { clearTimeout(timeout); element.close(); };
  }, []);
  return (
    <dialog ref={dialog} className="demo-splash" aria-label="Welcome To Recoup" data-reduced-motion={reduced}>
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
      <button type="button" className="primary" onClick={() => dialog.current?.close()}>Enter Saving Board</button>
    </dialog>
  );
}
