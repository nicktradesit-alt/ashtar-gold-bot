"use client"

import { useEffect, useState } from "react"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { BandChart } from "@/components/band-chart"
import type { PaperSession, Simulation } from "@/lib/types"

type FormState = {
  h: string
  mult: string
  buffer_points: string
  stop_loss_pct: string
  qty_percent: string
  spread_price: string
  slippage_price: string
  commission_per_side_per_unit: string
  modification: boolean
  ema170_side: boolean
  hypertrend_alignment: boolean
}

const initialForm: FormState = {
  h: "8",
  mult: "3",
  buffer_points: "2",
  stop_loss_pct: "5",
  qty_percent: "100",
  spread_price: "0",
  slippage_price: "0",
  commission_per_side_per_unit: "0",
  modification: false,
  ema170_side: false,
  hypertrend_alignment: false,
}

export function Terminal({ initialReport = null }: { initialReport?: Simulation | null }) {
  const [report, setReport] = useState<Simulation | null>(initialReport)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(initialReport == null)
  const [form, setForm] = useState<FormState>(initialForm)
  const [show, setShow] = useState({ bands: true, repaint: true, emas: true, hypertrend: true })
  const [entryTimeframe, setEntryTimeframe] = useState("15m")
  const [killSwitch, setKillSwitch] = useState(true)
  const [session, setSession] = useState<PaperSession | null>(null)
  const [armMessage, setArmMessage] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [imported, setImported] = useState<Record<string, unknown>[] | null>(null)

  useEffect(() => {
    if (initialReport == null) {
      void load({ origin: "synthetic" })
    }
  }, [initialReport])

  async function load(payload: Record<string, unknown>) {
    setLoading(true)
    setError(null)
    try {
      const response = await fetch("/api/simulation", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(payload),
      })
      const body = (await response.json()) as Simulation & { error?: string }
      if (!response.ok || body.orders_disarmed !== true) {
        throw new Error(body.error || "The local engine did not return a disarmed simulation.")
      }
      setReport(body)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The local engine did not return a simulation.")
    } finally {
      setLoading(false)
    }
  }

  async function runPaperSession(nextKill: boolean) {
    setBusy(true)
    try {
      const response = await fetch("/api/paper-session", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ connection: "offline", kill_switch: nextKill }),
      })
      const body = (await response.json()) as PaperSession
      setSession(body)
    } catch (caught) {
      setSession({
        ok: false,
        connection: "offline",
        kill_switch: nextKill,
        orders_disarmed: true,
        bars: 0,
        applied: 0,
        entry_gates: 0,
        halted: "request_failed",
        event_count: 0,
        error: caught instanceof Error ? caught.message : "Paper session failed.",
      })
    } finally {
      setBusy(false)
    }
  }

  async function attemptArm() {
    const response = await fetch("/api/arm", { method: "POST" })
    const body = (await response.json()) as { error?: string }
    setArmMessage(body.error || "Arming refused.")
  }

  async function importCsv(file: File) {
    const text = await file.text()
    const lines = text.trim().split(/\r?\n/).filter(Boolean)
    const start = lines[0]?.toLowerCase().includes("time") ? 1 : 0
    const candles = lines.slice(start).map((line) => {
      const [time, open, high, low, close] = line.split(",").map((item) => item.trim())
      return { time, open: Number(open), high: Number(high), low: Number(low), close: Number(close) }
    })
    setImported(candles)
    await load({ origin: "user_csv", candles, ...payloadFromForm(form) })
  }

  return (
    <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-4 px-4 py-4 md:px-6">
      <header className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div>
          <p className="text-xs tracking-[0.22em] text-primary uppercase">Gold · 15-minute entries · 1h and 4h bias</p>
          <h1 className="font-heading text-3xl font-semibold tracking-tight">Gold console</h1>
          <p className="max-w-2xl text-sm text-muted-foreground">
            Snapshot bands are computed on the entry timeframe. The default is 15 minutes. A touch of the red lower
            band is a provisional buy and a touch of the teal upper band is a provisional sell. Both the closed
            1-hour and the closed 4-hour HyperTrend must agree. Orders stay disarmed.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Badge>OFFLINE</Badge>
          <Badge variant="destructive">ORDERS DISARMED</Badge>
          <Badge variant="outline">UNARMED</Badge>
        </div>
      </header>

      {error ? (
        <Alert variant="destructive">
          <AlertTitle>Simulation unavailable</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Card>
          <CardHeader className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div className="flex items-center gap-3">
              <CardTitle>Synthetic chart</CardTitle>
              <label className="flex items-center gap-2 text-xs text-muted-foreground">
                Entry
                <select
                  className="rounded-md border bg-background px-2 py-1 text-xs text-foreground"
                  value={entryTimeframe}
                  onChange={(event) => {
                    const next = event.target.value
                    setEntryTimeframe(next)
                    void load({
                      origin: imported ? "user_csv" : "synthetic",
                      ...(imported ? { candles: imported } : {}),
                      entry_timeframe: next,
                    })
                  }}
                >
                  <option value="15m">15m</option>
                  <option value="5m">5m</option>
                  <option value="1m">1m</option>
                  <option value="1h">1h</option>
                </select>
              </label>
            </div>
            <div className="flex flex-wrap gap-3 text-xs">
              <SeriesToggle label="Snapshot bands" checked={show.bands} onChange={(bands) => setShow({ ...show, bands })} />
              <SeriesToggle label="Repaint curve" checked={show.repaint} onChange={(repaint) => setShow({ ...show, repaint })} />
              <SeriesToggle label="EMAs" checked={show.emas} onChange={(emas) => setShow({ ...show, emas })} />
              <SeriesToggle
                label="HyperTrend"
                checked={show.hypertrend}
                onChange={(hypertrend) => setShow({ ...show, hypertrend })}
              />
            </div>
          </CardHeader>
          <CardContent>
            {loading || !report ? (
              <div className="flex h-[560px] items-center justify-center text-sm text-muted-foreground">
                Computing the fictional 15-minute path and the unarmed band snapshots…
              </div>
            ) : (
              <BandChart report={report} show={show} />
            )}
            <p className="mt-2 text-xs text-muted-foreground">
              Solid teal is the upper band and solid red is the lower band. Dots mark provisional touches, not orders.
              Dashed lines are the repainting curve. They are display-only and do not create entries.
              EMA 100 aqua, 170 orange, 610 blue, and 1585 red stay overlays on the entry timeframe. Direction bias is
              the closed 1-hour and closed 4-hour HyperTrend, and both must agree. An opposite-band touch does not
              close an open trade. The old ASHTAR close-cross rules are inactive.
            </p>
          </CardContent>
        </Card>

        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle>Connection and gates</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3 text-sm">
              <Row label="Connection" value="OFFLINE" />
              <Row label="Broker transmission" value="Disarmed" />
              <Row label="Demo host allowlist" value="demo.tradelocker.com only" />
              <Row label="Credentials" value="Not collected" />
              <Row label="Entry timeframe" value={report?.entry_timeframe ?? entryTimeframe} />
              <Row label="1H direction" value={report?.htf?.direction_1h ?? "—"} />
              <Row label="4H direction" value={report?.htf?.direction_4h ?? "—"} />
              <Row label="HTF filter" value={report?.htf ? `${report.htf.mode} · ${report.htf.method}` : "—"} />
              <Row label="Studio import" value="Not a supported entry point" />
              <ul className="flex list-disc flex-col gap-1 pl-4 text-xs text-muted-foreground">
                {(report?.arm_blockers ?? []).map((item) => (
                  <li key={item}>{item.replaceAll("_", " ")}</li>
                ))}
              </ul>
              <div className="flex items-center justify-between gap-3">
                <Label htmlFor="kill-switch">Kill switch</Label>
                <Switch
                  id="kill-switch"
                  checked={killSwitch}
                  onCheckedChange={(checked) => {
                    setKillSwitch(checked)
                    void runPaperSession(checked)
                  }}
                />
              </div>
              <p className="text-xs text-muted-foreground">
                Engaged by default. It blocks new paper-session entries. It cannot be used to enable a broker order.
              </p>
              <Button type="button" variant="outline" disabled={busy} onClick={() => void runPaperSession(killSwitch)}>
                {busy ? "Replaying…" : "Replay paper session"}
              </Button>
              {session ? (
                <p className="text-xs text-muted-foreground">
                  {session.error
                    ? session.error
                    : `${session.connection} · kill switch ${session.kill_switch ? "on" : "off"} · ${session.entry_gates} blocked signal events · ${session.applied} candles applied · transmission still disarmed${session.halted ? ` · halted: ${session.halted}` : ""}.`}
                </p>
              ) : null}
              <Button type="button" variant="destructive" onClick={() => void attemptArm()}>
                Attempt to arm
              </Button>
              {armMessage ? <p className="text-xs text-destructive">{armMessage}</p> : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Reference accounting</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-2 text-sm">
              <Row label="Virtual balance" value={money(report?.account.virtual_balance)} />
              <Row label="Closed P&L" value={money(report?.account.closed_pnl)} />
              <Row label="Peak-to-trough" value={money(report?.account.max_drawdown_cash)} />
              <Row
                label="Open position"
                value={
                  report?.account.open_position
                    ? `${report.account.open_position.side > 0 ? "long" : "short"} ${report.account.open_position.qty.toFixed(4)}`
                    : "Flat"
                }
              />
              <p className="text-xs text-muted-foreground">{report?.account.accounting_note}</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Latest confirmed candle</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-2 text-sm">
              <Row label="Open time" value={report ? stamp(report.latest_confirmed_candle.time) : "—"} />
              <Row label="Close" value={report ? report.latest_confirmed_candle.close.toFixed(2) : "—"} />
              <p className="text-xs text-muted-foreground">{report?.next_evaluation.text}</p>
              <p className="text-xs text-muted-foreground">
                Next candle opens {report ? stamp(report.next_evaluation.earliest_open) : "—"} on this series clock.
              </p>
            </CardContent>
          </Card>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Reference inputs</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <Field label="Gaussian h" value={form.h} onChange={(h) => setForm({ ...form, h })} />
          <Field label="MAE multiplier" value={form.mult} onChange={(mult) => setForm({ ...form, mult })} />
          <Field
            label="Buffer, price units"
            value={form.buffer_points}
            onChange={(buffer_points) => setForm({ ...form, buffer_points })}
          />
          <Field
            label="Inactive reference stop % (not applied)"
            value={form.stop_loss_pct}
            onChange={(stop_loss_pct) => setForm({ ...form, stop_loss_pct })}
          />
          <Field
            label="Inactive reference equity % (not applied)"
            value={form.qty_percent}
            onChange={(qty_percent) => setForm({ ...form, qty_percent })}
          />
          <Field
            label="Spread, price units"
            value={form.spread_price}
            onChange={(spread_price) => setForm({ ...form, spread_price })}
          />
          <Field
            label="Slippage, price units"
            value={form.slippage_price}
            onChange={(slippage_price) => setForm({ ...form, slippage_price })}
          />
          <Field
            label="Commission / side / unit"
            value={form.commission_per_side_per_unit}
            onChange={(commission_per_side_per_unit) => setForm({ ...form, commission_per_side_per_unit })}
          />
          <div className="flex flex-col gap-2 md:col-span-2">
            <div className="flex items-center justify-between gap-3">
              <Label htmlFor="modification">EMA and HyperTrend filters stay off</Label>
              <Switch
                id="modification"
                checked={form.modification}
                onCheckedChange={(modification) => setForm({ ...form, modification })}
              />
            </div>
            <p className="text-xs text-muted-foreground">
              These overlays do not create entries. The checkboxes are stored with a run and are not filters. The
              inactive ASHTAR reference still uses a 5% price stop and 100% of a 50,000 unit book. That book is not
              this $100 profile.
            </p>
            <label className="flex items-center gap-2 text-xs">
              <input
                type="checkbox"
                checked={form.ema170_side}
                onChange={(event) => setForm({ ...form, ema170_side: event.target.checked })}
              />
              EMA 170 side filter, only if the modification switch is on
            </label>
            <label className="flex items-center gap-2 text-xs">
              <input
                type="checkbox"
                checked={form.hypertrend_alignment}
                onChange={(event) => setForm({ ...form, hypertrend_alignment: event.target.checked })}
              />
              HyperTrend direction filter, only if the modification switch is on
            </label>
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="csv">Import OHLC CSV</Label>
            <Input
              id="csv"
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => {
                const file = event.target.files?.[0]
                if (file) void importCsv(file)
              }}
            />
            <p className="text-xs text-muted-foreground">
              Columns: time, open, high, low, close. Five-minute UTC bars are aggregated when the entry timeframe is 15m.
            </p>
          </div>
          <div className="flex items-end gap-2">
            <Button
              type="button"
              onClick={() =>
                void load({
                  origin: imported ? "user_csv" : "synthetic",
                  ...(imported ? { candles: imported } : {}),
                  ...payloadFromForm(form),
                  entry_timeframe: entryTimeframe,
                })
              }
            >
              Run reference replay
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setForm(initialForm)
                setImported(null)
                setEntryTimeframe("15m")
                void load({ origin: "synthetic", entry_timeframe: "15m" })
              }}
            >
              Reset synthetic
            </Button>
          </div>
        </CardContent>
      </Card>

      <Tabs defaultValue="ledger">
        <TabsList>
          <TabsTrigger value="ledger">Ledger</TabsTrigger>
          <TabsTrigger value="guarded">Guarded preview</TabsTrigger>
          <TabsTrigger value="assumptions">Reference timing</TabsTrigger>
          <TabsTrigger value="broker">Broker differences</TabsTrigger>
          <TabsTrigger value="setup">Demo setup</TabsTrigger>
        </TabsList>
        <TabsContent value="ledger">
          <Card>
            <CardContent className="pt-4">
              {report && report.trades.length === 0 ? (
                <p className="pb-3 text-sm text-muted-foreground">
                  No band cross on this path. The bot stays flat when a completed candle does not cross.
                </p>
              ) : null}
              <div className="max-h-[420px] overflow-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Time</TableHead>
                      <TableHead>Event</TableHead>
                      <TableHead>Reason</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {(report?.ledger ?? []).map((event, index) => (
                      <TableRow key={`${event.time}-${event.type}-${index}`}>
                        <TableCell className="whitespace-nowrap font-mono text-xs">{stamp(event.time)}</TableCell>
                        <TableCell className="whitespace-nowrap">{event.type.replaceAll("_", " ")}</TableCell>
                        <TableCell className="text-muted-foreground">{event.text}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </CardContent>
          </Card>
        </TabsContent>
        <TabsContent value="guarded">
          <Card>
            <CardContent className="flex flex-col gap-3 pt-4 text-sm">
              <p className="text-muted-foreground">
                Proposed caps are 0.25% of equity at risk and 20% notional. They are not approved, they use example
                contract math rather than a GatesFX specification, and the order quantity is left unresolved because
                the public API calls qty units while the official Python client treats small numbers like lots.
                Nothing is submitted.
              </p>
              <div className="max-h-[420px] overflow-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Signal</TableHead>
                      <TableHead>Lots</TableHead>
                      <TableHead>Units</TableHead>
                      <TableHead>Risk cash</TableHead>
                      <TableHead>Decision</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {(report?.guarded_preview ?? []).map((row) => (
                      <TableRow key={row.trade_id}>
                        <TableCell>{row.trade_id}</TableCell>
                        <TableCell>{row.lots ?? "—"}</TableCell>
                        <TableCell>{row.units ?? "—"}</TableCell>
                        <TableCell>{row.actual_risk_cash ?? "—"}</TableCell>
                        <TableCell>
                          {row.accepted ? row.binding_constraint : row.reason} · qty not chosen · {row.transmission}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </CardContent>
          </Card>
        </TabsContent>
        <TabsContent value="assumptions">
          <Card>
            <CardContent className="pt-4">
              <ul className="flex list-disc flex-col gap-2 pl-5 text-sm text-muted-foreground">
                {(report?.assumptions ?? []).map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </TabsContent>
        <TabsContent value="setup">
          <Card>
            <CardContent className="flex flex-col gap-3 pt-4 text-sm text-muted-foreground">
              <p>
                Logging into GatesFX does not start this program. TradeLocker Studio is inside the desktop app.
                Public docs do not describe an import that loads this project, so there is no Studio adapter here.
              </p>
              <p>{report?.studio?.blocker}</p>
              <p>
                Later demo use, still not enabled in this build: install the package, keep secrets in environment
                variables named TL_EMAIL, TL_PASSWORD, and TL_SERVER, and point only at https://demo.tradelocker.com.
                Run <span className="font-mono">ashtar preflight</span>. It does not log in. Live hosts stay rejected.
              </p>
              <p>
                Risk proposal: 2.5% of equity per trade, stop distance {report?.risk_proposal?.atr_multiple}×
                ATR(14)
                {report?.risk_proposal?.stop_distance_price
                  ? ` (${report.risk_proposal.stop_distance_price} price units on this fictional path)`
                  : ""}
                . A 25% drop from the equity peak flattens and stays halted until a person re-arms. Risk stays at 2.5% until that halt. The daily cap is 10% of equity at the start of the UTC day, and a new entry is blocked when its stop would use more than the day has left. Those limits are not a
                guarantee. The design is not an optimized result.
              </p>
              <p>
                Target schedule from committed margin: {(report?.target_schedule?.rates ?? []).join(", ")}. Next rate{" "}
                {report?.target_schedule?.next_rate}. {report?.target_schedule?.example_only.label} Currency target now:{" "}
                {report?.target_schedule?.live_target_pnl ?? report?.target_schedule?.reason}.
              </p>
              <p>
                Preflight contacted a broker: {report?.preflight?.contacted ? "yes" : "no"}. Arming ready: no.
              </p>
              <ul className="list-disc pl-5">
                {(report?.preflight?.checks ?? []).map((item) => (
                  <li key={item.name}>
                    {item.name}: {item.ok ? "pass" : "fail"} — {item.detail}
                  </li>
                ))}
              </ul>
              <p>{report?.inactive_pine_reference?.note}</p>
            </CardContent>
          </Card>
        </TabsContent>
        <TabsContent value="broker">
          <Card>
            <CardContent className="pt-4">
              <ul className="flex list-disc flex-col gap-2 pl-5 text-sm text-muted-foreground">
                {(report?.broker_differences ?? []).map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  )
}

function payloadFromForm(form: FormState) {
  return {
    params: {
      h: Number(form.h),
      mult: Number(form.mult),
      buffer_points: Number(form.buffer_points),
      stop_loss_pct: Number(form.stop_loss_pct),
      qty_percent: Number(form.qty_percent),
    },
    fill: {
      spread_price: Number(form.spread_price),
      slippage_price: Number(form.slippage_price),
      commission_per_side_per_unit: Number(form.commission_per_side_per_unit),
    },
    modifications: {
      enabled: form.modification,
      ema170_side: form.ema170_side,
      hypertrend_alignment: form.hypertrend_alignment,
    },
  }
}

function SeriesToggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <label className="flex items-center gap-1.5">
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
      {label}
    </label>
  )
}

function Field({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  const id = label.replaceAll(/[^a-z0-9]+/gi, "-").toLowerCase()
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Input id={id} value={value} inputMode="decimal" onChange={(event) => onChange(event.target.value)} />
    </div>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span className="text-muted-foreground">{label}</span>
      <span className="text-right font-mono text-xs">{value}</span>
    </div>
  )
}

function money(value: number | null | undefined) {
  if (value == null || !Number.isFinite(value)) return "—"
  return value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function stamp(value: string) {
  return value.slice(0, 16).replace("T", " ")
}
