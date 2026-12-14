import Link from "next/link";
import { Download, Film, LayoutGrid, Presentation } from "lucide-react";
import { recoupSlogan } from "../lib/brand";
import { savingBoardUrl } from "../lib/showcase-paths";

export const showcaseLinks = [
  { href: "/pitch", label: "Pitch Deck", icon: Presentation },
  { href: "/video", label: "Demo Video", icon: Film },
] as const;

const showcaseTabs = [
  { href: "/?view=board", label: "Saving Board", icon: LayoutGrid },
  ...showcaseLinks,
] as const;

export function ShowcaseTabs({ current }: { current: (typeof showcaseTabs)[number]["href"] }) {
  return (
    <nav className="showcase-tabs" aria-label="Showcase Navigation">
      {showcaseTabs.map(({ href, label, icon: Icon }) => (
        <Link className="showcase-tab" key={href} href={href === "/?view=board" ? savingBoardUrl : href} aria-current={current === href ? "page" : undefined}>
          <Icon size={17} aria-hidden="true" /> {href === "/?view=board" && process.env.NEXT_PUBLIC_RECOUP_STATIC_SHOWCASE === "1" && !process.env.NEXT_PUBLIC_RECOUP_LIVE_BOARD_URL ? "Project Home" : label}
        </Link>
      ))}
    </nav>
  );
}

export function ShowcaseNav({ current, download }: {
  current: (typeof showcaseLinks)[number]["href"];
  download: { href: string; label: string; filename: string };
}) {
  const title = showcaseLinks.find(({ href }) => href === current)?.label;

  return (
    <>
      <header className="pitch-header">
        <h1>{title}</h1>
        <a className="pitch-button pitch-download" href={download.href} aria-label={`Download ${download.label}`}
          download={download.filename}>
          <Download size={18} aria-hidden="true" /> {download.label}
        </a>
      </header>
      <p className="showcase-slogan">{recoupSlogan}</p>
      <ShowcaseTabs current={current} />
    </>
  );
}
