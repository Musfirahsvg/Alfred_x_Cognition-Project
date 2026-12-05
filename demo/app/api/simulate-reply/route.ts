// Forwards a simulated client reply to the API's n8n webhook, adding the
// webhook secret server-side so it never reaches the browser. Anyone who can
// reach this route can post replies, so it is off unless explicitly enabled.
const enabled = () => process.env.ENABLE_REPLY_SIMULATION === "true";

export async function GET() {
  return Response.json({ enabled: enabled() });
}

export async function POST(request: Request) {
  if (!enabled()) {
    return Response.json(
      { detail: "Reply simulation is disabled (set ENABLE_REPLY_SIMULATION=true)" },
      { status: 403 },
    );
  }
  const apiUrl = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");
  if (!apiUrl) return Response.json({ detail: "NEXT_PUBLIC_API_URL is not set" }, { status: 500 });

  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (process.env.N8N_WEBHOOK_SECRET) headers["X-Webhook-Secret"] = process.env.N8N_WEBHOOK_SECRET;

  const res = await fetch(`${apiUrl}/webhook/reply`, {
    method: "POST",
    headers,
    body: await request.text(),
  });
  return new Response(await res.text(), {
    status: res.status,
    headers: { "Content-Type": "application/json" },
  });
}
