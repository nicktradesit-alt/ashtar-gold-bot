import { runEngine } from "@/lib/engine"

const cache = new Map<string, unknown>()

export async function POST(request: Request) {
  const body = (await request.json().catch(() => null)) as Record<string, unknown> | null
  if (!body || typeof body !== "object") {
    return Response.json({ ok: false, error: "Request body must be a JSON object." }, { status: 400 })
  }
  if (body.arm_broker === true) {
    return Response.json(
      { ok: false, error: "Broker arming is not available in this build. No request was sent." },
      { status: 409 },
    )
  }
  const origin = body.origin ?? "synthetic"
  if (origin !== "synthetic" && origin !== "user_csv") {
    return Response.json({ ok: false, error: "Origin must be synthetic or user_csv." }, { status: 400 })
  }
  const key = JSON.stringify(body)
  const cached = cache.get(key)
  if (cached) {
    return Response.json(cached)
  }
  try {
    const report = await runEngine("simulate", body)
    cache.set(key, report)
    return Response.json(report)
  } catch (error) {
    const message = error instanceof Error ? error.message.slice(0, 500) : "simulation failed"
    return Response.json({ ok: false, error: message }, { status: 500 })
  }
}
