import catalog from "../../../../data/auto_demo.json";

export const dynamic = "force-static";

// Publish only the merchant's offer. No customer statement or attendance data.
export function GET() {
  return Response.json(catalog.internet.offer);
}
