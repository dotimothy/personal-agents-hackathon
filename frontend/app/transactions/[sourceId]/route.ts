// Serve the same receipt that the merchant presents to Notte.
export async function GET(_: Request, { params }: { params: Promise<{ sourceId: string }> }) {
  const { sourceId } = await params;
  if (!/^[a-zA-Z0-9_-]+$/.test(sourceId)) return new Response("Transaction not found", { status: 404 });
  const port = process.env.RECOUP_MERCHANT_PORT || "8001";
  if (!/^\d{1,5}$/.test(port)) return new Response("Merchant unavailable", { status: 503 });
  try {
    const page = await fetch(`http://127.0.0.1:${port}/transactions/${sourceId}`, {
      cache: "no-store", redirect: "error",
    });
    if (!page.ok) return new Response(page.status === 404 ? "Transaction not found" : "Merchant unavailable", { status: page.status });
    return new Response(page.body, { headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
    } });
  } catch {
    return new Response("Merchant unavailable", { status: 503 });
  }
}
