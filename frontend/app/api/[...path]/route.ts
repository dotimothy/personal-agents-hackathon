import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";
const readPaths =
  /^(?:dashboard|board\/requests\/[0-9]+|auto-mode|mail|messages|events|transactions|browser\/live|browser\/(?:frames|video)\/[0-9]+|cards(?:\/products)?|rewards\/history|missions\/[A-Za-z0-9_-]+\/evidence)$/;
const writePaths =
  /^(?:messages|mail\/refund-request|cards|rewards\/recommend|agent\/scan|demo\/restart|missions\/[A-Za-z0-9_-]+\/(?:approve|reject))$/;
type Context = { params: Promise<{ path: string[] }> };

async function proxy(req: NextRequest, { params }: Context) {
  const host = req.headers.get("host") || "";
  if (!/^(?:localhost|127\.0\.0\.1)(?::\d+)?$/.test(host))
    return new Response(null, { status: 403 });
  const route = (await params).path.join("/");
  if (route === "demo/restart" && (req.headers.has("cf-ray") || req.headers.has("cf-connecting-ip")))
    return Response.json({ detail: "Open the local dashboard to restart the demo." }, { status: 403 });
  const writing = req.method !== "GET";
  const allowed =
    req.method === "PUT"
      ? /^auto-mode$/
      : req.method === "DELETE"
        ? /^(?:messages|cards\/[A-Za-z0-9_-]+)$/
        : req.method === "PATCH"
          ? /^cards\/[A-Za-z0-9_-]+$/
          : writing
            ? writePaths
            : readPaths;
  if (!allowed.test(route)) return new Response(null, { status: 404 });
  const headers = new Headers();
  if (writing) {
    const origin = req.headers.get("origin");
    if (
      (origin && origin !== "http://" + host) ||
      req.headers.get("X-Recoup-Client") !== "dashboard" ||
      req.headers.get("content-type")?.split(";")[0] !== "application/json"
    ) {
      return Response.json(
        { detail: "The dashboard could not verify this request." },
        { status: 403 },
      );
    }
    headers.set("X-Recoup-Client", "dashboard");
    headers.set("Content-Type", "application/json");
  }
  const cursor = req.headers.get("Last-Event-ID");
  if (cursor && /^\d+$/.test(cursor)) headers.set("Last-Event-ID", cursor);
  const port = process.env.RECOUP_API_PORT || "8000";
  if (!/^\d{1,5}$/.test(port)) return new Response(null, { status: 503 });
  try {
    const upstream = await fetch(`http://127.0.0.1:${port}/${route}`, {
      method: req.method,
      headers,
      body: writing ? await req.text() : undefined,
      signal: req.signal,
      cache: "no-store",
      redirect: "error",
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "Content-Type":
          upstream.headers.get("Content-Type") || "application/json",
        "Cache-Control": "no-store, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    return Response.json(
      { detail: "The local Recoup service is unavailable." },
      { status: 503 },
    );
  }
}
export {
  proxy as GET,
  proxy as POST,
  proxy as PATCH,
  proxy as DELETE,
  proxy as PUT,
};
