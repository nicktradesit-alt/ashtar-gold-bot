import { runEngine } from "@/lib/engine"

export async function POST(request: Request) {
  const body = (await request.json().catch(() => null)) as Record<string, unknown> | null
  if (!body || typeof body !== "object") {
    return Response.json({ ok: false, error: "Request body must be a JSON object." }, { status: 400 })
  }
  if (body.arm_broker === true || body.connection === "live") {
    return Response.json(
      { ok: false, error: "Live connection and broker arming are rejected. No request was sent." },
      { status: 409 },
    )
  }
  try {
    const result = await runEngine("paper-session", {
      origin: "synthetic",
      connection: body.connection === "demo_disarmed" ? "demo_disarmed" : "offline",
      kill_switch: body.kill_switch !== false,
    })
    return Response.json(result)
  } catch (error) {
    const message = error instanceof Error ? error.message.slice(0, 500) : "paper session failed"
    return Response.json({ ok: false, error: message }, { status: 500 })
  }
}
