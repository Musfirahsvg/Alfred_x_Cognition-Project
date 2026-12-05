// Forwards a simulated client reply to the API's n8n webhook, adding the
// webhook secret server-side so it never reaches the browser.
export async function POST(request: Request) {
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
