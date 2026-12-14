const basePath = process.env.NEXT_PUBLIC_RECOUP_SHOWCASE_BASE_PATH ?? "";

export function showcaseAsset(path: string) {
  return basePath + path;
}

export const savingBoardUrl = process.env.NEXT_PUBLIC_RECOUP_LIVE_BOARD_URL || (process.env.NEXT_PUBLIC_RECOUP_STATIC_SHOWCASE === "1" ? "/" : "/?view=board");
export const pitchDownloadUrl = process.env.NEXT_PUBLIC_RECOUP_STATIC_SHOWCASE === "1"
  ? showcaseAsset("/recoup-saving-board.pptx")
  : "/pitch/download";
