import catalog from "../../../../data/auto_demo.json";

// Browsers and Notte see the merchant's page. API clients can still read the published offer as JSON.
export async function GET(request: Request) {
  const vary = { Vary: "Accept" };
  if (!request.headers.get("accept")?.includes("text/html")) {
    return Response.json(catalog.internet.offer, { headers: vary });
  }
  const port = process.env.RECOUP_MERCHANT_PORT || "8001";
  if (!/^\d{1,5}$/.test(port)) return new Response(null, { status: 503 });
  try {
    const page = await fetch(`http://127.0.0.1:${port}/offers/internet`, { cache:"no-store", redirect:"error" });
    return new Response(page.body, { status:page.status, headers: {
      ...vary, "Content-Type":"text/html; charset=utf-8", "Cache-Control":"no-store",
      "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
    } });
  } catch {
    return new Response("Offer page unavailable.", { status:503, headers:vary });
  }
}
