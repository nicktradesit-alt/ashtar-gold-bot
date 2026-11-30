export async function POST() {
  return Response.json(
    {
      ok: false,
      armed: false,
      orders_disarmed: true,
      error: "This build cannot arm broker execution. No login, no order, and no network call was made.",
    },
    { status: 409 },
  )
}
