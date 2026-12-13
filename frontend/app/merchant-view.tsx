import { useState } from "react";
import type { BrowserFrame } from "../lib/contracts";

export function MerchantView({ frames, active }: { frames: BrowserFrame[]; active: boolean }) {
  const [selected, setSelected] = useState<number | null>(null);
  const latest = frames.at(-1);
  if (!latest && !active) return null;
  const frame = frames.find(item => item.id === selected) ?? latest;
  return <section className="merchant-view" aria-label="Merchant Browser">
    <h3>Merchant Browser</h3>
    <p role="status">{active ? (latest ? "Live page captures" : "Opening the merchant page…") : "Session ended"}{frame ? ` · ${frame.provider}` : ""}</p>
    {frame && <><img src={`/api/browser/frames/${frame.id}`} alt={`${frame.provider} browser showing the ${frame.stage.toLowerCase()} page`} />
      <div className="frame-controls">{frames.map(item => <button className="quiet" key={item.id}
        aria-pressed={item.id === frame.id} onClick={() => setSelected(item.id === latest?.id ? null : item.id)}>{item.stage}</button>)}
        {active && selected !== null && <button className="quiet" onClick={() => setSelected(null)}>Follow Live</button>}
      </div></>}
  </section>;
}
