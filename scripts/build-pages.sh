#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
frontend="$root/frontend"
output="${1:-$root/.recoup/pages-site}"
stage="$(mktemp -d "${TMPDIR:-/tmp}/recoup-pages.XXXXXX")"
trap 'rm -rf -- "$stage"' EXIT

# Export the project page, presentation and recording. The dashboard and API require the demo launcher.
mkdir -p "$stage/app/pitch" "$stage/app/video" "$stage/lib" "$stage/public"
cp "$frontend"/{package.json,tsconfig.json,postcss.config.mjs} "$stage/"
cp "$frontend/app"/{layout.tsx,styles.css,workspace-surfaces.css,icon.png,showcase-nav.tsx} "$stage/app/"
cp "$frontend/app/pitch"/{page.tsx,pitch-viewer.tsx,pitch.css} "$stage/app/pitch/"
cp "$frontend/app/video"/{page.tsx,demo-player.tsx} "$stage/app/video/"
cp "$frontend/lib"/{brand.ts,showcase-paths.ts} "$stage/lib/"
cp -R "$frontend/app/project" "$stage/app/"
cp "$frontend/public/recoup-gold-sash.webp" "$stage/public/"
cp -R "$frontend/public/pitch" "$frontend/public/showcase" "$stage/public/"
cp "$root/design/showcase/recoup-saving-board.pptx" "$stage/public/"
ln -s "$frontend/node_modules" "$stage/node_modules"

cat > "$stage/next.config.mjs" <<'CONFIG'
export default {
  output: "export",
  basePath: process.env.NEXT_PUBLIC_RECOUP_SHOWCASE_BASE_PATH,
  trailingSlash: true,
};
CONFIG
cat > "$stage/app/page.tsx" <<'PAGE'
export { default, metadata } from "./project/page";
PAGE

(
  cd "$stage"
  export NEXT_TELEMETRY_DISABLED=1
  export NEXT_PUBLIC_RECOUP_STATIC_SHOWCASE=1
  export NEXT_PUBLIC_RECOUP_SHOWCASE_BASE_PATH="${RECOUP_PAGES_BASE_PATH-/personal-agents-hackathon}"
  export NEXT_PUBLIC_RECOUP_LIVE_BOARD_URL="${RECOUP_PAGES_LIVE_BOARD_URL:-}"
  node node_modules/next/dist/bin/next build --webpack
)

mkdir -p "$output"
cp -R "$stage/out/." "$output/"
touch "$output/.nojekyll"
