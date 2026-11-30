import { Terminal } from "@/components/terminal"
import { runEngine } from "@/lib/engine"
import type { Simulation } from "@/lib/types"

const BANNER = "SYNTHETIC DATA · OFFLINE · ORDERS DISARMED · NOT GATESFX · NOT A MARKET QUOTE"

export const instant = false

export default async function Home() {
  const report = (await runEngine("simulate", { origin: "synthetic" })) as Simulation
  return (
    <main className="min-h-screen">
      <p className="bg-primary px-4 py-2 text-center text-xs font-semibold tracking-[0.14em] text-primary-foreground uppercase">
        {BANNER}
      </p>
      <Terminal initialReport={report} />
    </main>
  )
}
