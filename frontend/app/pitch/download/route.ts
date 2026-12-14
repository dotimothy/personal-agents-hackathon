import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

export const dynamic = "force-static";

export async function GET() {
  const deck = await readFile(resolve(process.cwd(), "../design/showcase/recoup-saving-board.pptx"));
  return new Response(new Uint8Array(deck), {
    headers: {
      "Content-Type": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
      "Content-Disposition": 'attachment; filename="Recoup - The Saving Board.pptx"',
    },
  });
}
