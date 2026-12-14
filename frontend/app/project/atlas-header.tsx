import Link from "next/link";
import { Map, Presentation, Code2, Film } from "lucide-react";

import { savingBoardUrl } from "../../lib/showcase-paths";

export function AtlasHeader() {
  return (
    <header className="atlas-bar">
      <Link
        href="/project"
        className="atlas-brand"
        aria-label="Recoup Project Home"
      >
        <Map />
        Recoup<span>.</span>
      </Link>
      <nav aria-label="Project">
        {savingBoardUrl !== "/" && (
          <Link href={savingBoardUrl}>Saving Board</Link>
        )}
        <Link href="/video">
          <Film />
          Demo Video
        </Link>
        <Link href="/pitch">
          <Presentation />
          Pitch Deck
        </Link>
        <a href="https://github.com/dotimothy/personal-agents-hackathon">
          <Code2 />
          GitHub
        </a>
      </nav>
    </header>
  );
}
