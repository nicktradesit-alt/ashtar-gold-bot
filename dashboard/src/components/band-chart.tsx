"use client"

import { useEffect, useRef } from "react"
import type { Simulation } from "@/lib/types"

type Show = {
  bands: boolean
  repaint: boolean
  emas: boolean
  hypertrend: boolean
}

const PAD = { top: 16, right: 72, bottom: 28, left: 12 }

export function BandChart({ report, show }: { report: Simulation; show: Show }) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const viewRef = useRef({ start: 0, count: 220 })
  const dragRef = useRef<{ x: number; start: number } | null>(null)

  useEffect(() => {
    const count = Math.min(220, report.candles.length)
    viewRef.current = { start: Math.max(0, report.candles.length - count), count }
    draw(canvasRef.current, report, show, viewRef.current, null)
  }, [report, show])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const onWheel = (event: WheelEvent) => {
      event.preventDefault()
      const view = viewRef.current
      const nextCount = Math.round(view.count * (event.deltaY > 0 ? 1.12 : 0.88))
      const count = Math.max(40, Math.min(report.candles.length, nextCount))
      const center = view.start + view.count / 2
      const start = clampStart(Math.round(center - count / 2), count, report.candles.length)
      viewRef.current = { start, count }
      draw(canvas, report, show, viewRef.current, null)
    }
    canvas.addEventListener("wheel", onWheel, { passive: false })
    return () => canvas.removeEventListener("wheel", onWheel)
  }, [report, show])

  return (
    <canvas
      ref={canvasRef}
      className="h-[560px] w-full touch-none rounded-lg bg-[#101417]"
      aria-label="Synthetic candlestick chart with Nadaraya-Watson bands"
      onPointerDown={(event) => {
        dragRef.current = { x: event.clientX, start: viewRef.current.start }
        event.currentTarget.setPointerCapture(event.pointerId)
      }}
      onPointerMove={(event) => {
        const canvas = canvasRef.current
        if (!canvas) return
        if (dragRef.current) {
          const width = canvas.clientWidth - PAD.left - PAD.right
          const shift = Math.round(((dragRef.current.x - event.clientX) / width) * viewRef.current.count)
          const start = clampStart(dragRef.current.start + shift, viewRef.current.count, report.candles.length)
          viewRef.current = { ...viewRef.current, start }
        }
        const rect = canvas.getBoundingClientRect()
        const index = indexAt(event.clientX - rect.left, viewRef.current, canvas.clientWidth)
        draw(canvas, report, show, viewRef.current, index)
      }}
      onPointerUp={() => {
        dragRef.current = null
      }}
      onPointerLeave={() => {
        dragRef.current = null
        draw(canvasRef.current, report, show, viewRef.current, null)
      }}
    />
  )
}

function clampStart(start: number, count: number, length: number) {
  return Math.max(0, Math.min(start, Math.max(0, length - count)))
}

function indexAt(x: number, view: { start: number; count: number }, width: number) {
  const plot = width - PAD.left - PAD.right
  const ratio = (x - PAD.left) / plot
  if (ratio < 0 || ratio > 1) return null
  return Math.min(view.start + view.count - 1, Math.max(view.start, Math.floor(view.start + ratio * view.count)))
}

function draw(
  canvas: HTMLCanvasElement | null,
  report: Simulation,
  show: Show,
  view: { start: number; count: number },
  hover: number | null,
) {
  if (!canvas) return
  const ratio = window.devicePixelRatio || 1
  const width = canvas.clientWidth
  const height = canvas.clientHeight
  canvas.width = Math.floor(width * ratio)
  canvas.height = Math.floor(height * ratio)
  const ctx = canvas.getContext("2d")
  if (!ctx) return
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
  ctx.clearRect(0, 0, width, height)
  ctx.fillStyle = "#101417"
  ctx.fillRect(0, 0, width, height)

  const plotW = width - PAD.left - PAD.right
  const plotH = height - PAD.top - PAD.bottom
  const end = Math.min(report.candles.length, view.start + view.count)
  const slice = report.candles.slice(view.start, end)
  if (slice.length === 0) return
  let min = Infinity
  let max = -Infinity
  const consider = (value: number | null) => {
    if (value == null || !Number.isFinite(value)) return
    min = Math.min(min, value)
    max = Math.max(max, value)
  }
  for (let i = view.start; i < end; i += 1) {
    const candle = report.candles[i]
    consider(candle.low)
    consider(candle.high)
    if (show.bands) {
      consider(report.bands.lower[i])
      consider(report.bands.upper[i])
    }
    if (show.repaint && report.repaint_bands) {
      consider(report.repaint_bands.lower[i])
      consider(report.repaint_bands.upper[i])
    }
  }
  const pad = (max - min) * 0.08 || 1
  min -= pad
  max += pad
  const yOf = (price: number) => PAD.top + ((max - price) / (max - min)) * plotH
  const xOf = (index: number) => PAD.left + ((index - view.start + 0.5) / view.count) * plotW

  ctx.strokeStyle = "rgba(255,255,255,0.05)"
  ctx.lineWidth = 1
  ctx.font = "11px ui-monospace, SFMono-Regular, monospace"
  for (let step = 0; step <= 4; step += 1) {
    const price = min + ((max - min) * step) / 4
    const y = yOf(price)
    ctx.beginPath()
    ctx.moveTo(PAD.left, y)
    ctx.lineTo(width - PAD.right, y)
    ctx.stroke()
    ctx.fillStyle = "#8b97a3"
    ctx.fillText(price.toFixed(2), width - PAD.right + 8, y + 4)
  }

  if (show.bands) fillBand(ctx, report, view.start, end, xOf, yOf)
  if (show.hypertrend) drawHyper(ctx, report, view.start, end, xOf, yOf)
  if (show.repaint && report.repaint_bands) {
    strokeSeries(ctx, report.repaint_bands.upper, view.start, end, xOf, yOf, "rgba(42,171,184,0.45)", 1, [4, 4])
    strokeSeries(ctx, report.repaint_bands.lower, view.start, end, xOf, yOf, "rgba(226,75,75,0.45)", 1, [4, 4])
  }
  if (show.bands) {
    strokeSeries(ctx, report.bands.upper, view.start, end, xOf, yOf, "#2aabb8", 1.6)
    strokeSeries(ctx, report.bands.lower, view.start, end, xOf, yOf, "#e24b4b", 1.6)
    strokeSeries(ctx, report.bands.estimate, view.start, end, xOf, yOf, "#9aa3ad", 1.1)
  }
  if (show.emas) {
    strokeSeries(ctx, report.overlays.ema1585, view.start, end, xOf, yOf, "#e24b4b", 1)
    strokeSeries(ctx, report.overlays.ema170, view.start, end, xOf, yOf, "#e89a3c", 1)
    strokeSeries(ctx, report.overlays.ema100, view.start, end, xOf, yOf, "#4fd2d2", 1)
    strokeSeries(ctx, report.overlays.ema610, view.start, end, xOf, yOf, "#5b8def", 1)
  }
  if (show.hypertrend) {
    strokeHyperAverage(ctx, report, view.start, end, xOf, yOf)
  }

  const body = Math.max(1.5, (plotW / view.count) * 0.62)
  for (let index = view.start; index < end; index += 1) {
    const candle = report.candles[index]
    const x = xOf(index)
    const up = candle.close >= candle.open
    ctx.strokeStyle = up ? "#2fbf86" : "#e15b64"
    ctx.fillStyle = ctx.strokeStyle
    ctx.beginPath()
    ctx.moveTo(x, yOf(candle.high))
    ctx.lineTo(x, yOf(candle.low))
    ctx.stroke()
    const top = yOf(Math.max(candle.open, candle.close))
    const bottom = yOf(Math.min(candle.open, candle.close))
    ctx.fillRect(x - body / 2, top, body, Math.max(1, bottom - top))
  }

  const bandX = xOf(report.warmup.first_band_index)
  if (bandX >= PAD.left && bandX <= width - PAD.right) {
    ctx.strokeStyle = "rgba(224,177,90,0.45)"
    ctx.setLineDash([3, 3])
    ctx.beginPath()
    ctx.moveTo(bandX, PAD.top)
    ctx.lineTo(bandX, height - PAD.bottom)
    ctx.stroke()
    ctx.setLineDash([])
    ctx.fillStyle = "#e0b15a"
    ctx.fillText("bands", bandX + 4, PAD.top + 12)
  }

  for (const touch of report.provisional_touches ?? []) {
    if (touch.kind === "ambiguous") continue
    const x = xOf(touch.bar_index)
    if (x < PAD.left || x > width - PAD.right) continue
    ctx.fillStyle = touch.kind === "buy" ? "#e24b4b" : "#2aabb8"
    ctx.beginPath()
    ctx.arc(x, yOf(touch.price), 3.5, 0, Math.PI * 2)
    ctx.fill()
  }

  for (const trade of report.trades) {
    const entry = report.candles.findIndex((item) => item.time === trade.entry_time)
    if (entry < view.start || entry >= end) continue
    const x = xOf(entry)
    const y = yOf(trade.entry_price)
    ctx.fillStyle = trade.side === "long" ? "#3ddc97" : "#ff5d5d"
    ctx.beginPath()
    if (trade.side === "long") {
      ctx.moveTo(x, y + 8)
      ctx.lineTo(x - 4, y + 14)
      ctx.lineTo(x + 4, y + 14)
    } else {
      ctx.moveTo(x, y - 8)
      ctx.lineTo(x - 4, y - 14)
      ctx.lineTo(x + 4, y - 14)
    }
    ctx.fill()
  }

  ctx.save()
  ctx.textAlign = "center"
  ctx.font = "700 34px ui-sans-serif, system-ui, sans-serif"
  ctx.lineWidth = 6
  ctx.strokeStyle = "rgba(16,20,23,0.72)"
  ctx.strokeText("SYNTHETIC · OFFLINE · DISARMED", width / 2, height / 2)
  ctx.fillStyle = "rgba(224,177,90,0.72)"
  ctx.fillText("SYNTHETIC · OFFLINE · DISARMED", width / 2, height / 2)
  ctx.restore()
  ctx.textAlign = "left"
  ctx.font = "11px ui-monospace, SFMono-Regular, monospace"
  ctx.fillStyle = "#8b97a3"
  const first = slice[0]?.time.slice(5, 16).replace("T", " ")
  const last = slice[slice.length - 1]?.time.slice(5, 16).replace("T", " ")
  ctx.fillText(`${first} → ${last} UTC`, PAD.left, height - 8)

  if (hover != null && report.candles[hover]) {
    const candle = report.candles[hover]
    const x = xOf(hover)
    ctx.strokeStyle = "rgba(224,177,90,0.7)"
    ctx.beginPath()
    ctx.moveTo(x, PAD.top)
    ctx.lineTo(x, height - PAD.bottom)
    ctx.stroke()
    const text = `${candle.time.slice(0, 16).replace("T", " ")}  O ${candle.open.toFixed(2)}  H ${candle.high.toFixed(2)}  L ${candle.low.toFixed(2)}  C ${candle.close.toFixed(2)}`
    ctx.fillStyle = "rgba(16,20,23,0.92)"
    ctx.fillRect(PAD.left, 4, Math.min(plotW, ctx.measureText(text).width + 16), 18)
    ctx.fillStyle = "#f2efe6"
    ctx.fillText(text, PAD.left + 8, 17)
  }
}

function fillBand(
  ctx: CanvasRenderingContext2D,
  report: Simulation,
  start: number,
  end: number,
  xOf: (index: number) => number,
  yOf: (price: number) => number,
) {
  ctx.beginPath()
  let drawing = false
  for (let index = start; index < end; index += 1) {
    const upper = report.bands.upper[index]
    if (upper == null) {
      drawing = false
      continue
    }
    const x = xOf(index)
    const y = yOf(upper)
    if (!drawing) {
      ctx.moveTo(x, y)
      drawing = true
    } else ctx.lineTo(x, y)
  }
  for (let index = end - 1; index >= start; index -= 1) {
    const lower = report.bands.lower[index]
    if (lower == null) continue
    ctx.lineTo(xOf(index), yOf(lower))
  }
  ctx.closePath()
  ctx.fillStyle = "rgba(88,156,214,0.16)"
  ctx.fill()
}

function drawHyper(
  ctx: CanvasRenderingContext2D,
  report: Simulation,
  start: number,
  end: number,
  xOf: (index: number) => number,
  yOf: (price: number) => number,
) {
  for (let index = start; index < end - 1; index += 1) {
    if (report.overlays.hyper_hide[index] || report.overlays.hyper_hide[index + 1]) continue
    const avg = report.overlays.hyper_avg[index]
    const next = report.overlays.hyper_avg[index + 1]
    const upper = report.overlays.hyper_upper[index]
    const lower = report.overlays.hyper_lower[index]
    const nextUpper = report.overlays.hyper_upper[index + 1]
    const nextLower = report.overlays.hyper_lower[index + 1]
    if (avg == null || next == null || upper == null || lower == null || nextUpper == null || nextLower == null) continue
    quad(ctx, index, index + 1, upper, nextUpper, avg, next, xOf, yOf, "rgba(226,75,75,0.13)")
    quad(ctx, index, index + 1, avg, next, lower, nextLower, xOf, yOf, "rgba(31,157,106,0.13)")
  }
}

function quad(
  ctx: CanvasRenderingContext2D,
  left: number,
  right: number,
  topLeft: number,
  topRight: number,
  bottomLeft: number,
  bottomRight: number,
  xOf: (index: number) => number,
  yOf: (price: number) => number,
  color: string,
) {
  ctx.beginPath()
  ctx.moveTo(xOf(left), yOf(topLeft))
  ctx.lineTo(xOf(right), yOf(topRight))
  ctx.lineTo(xOf(right), yOf(bottomRight))
  ctx.lineTo(xOf(left), yOf(bottomLeft))
  ctx.closePath()
  ctx.fillStyle = color
  ctx.fill()
}

function strokeSeries(
  ctx: CanvasRenderingContext2D,
  series: (number | null)[],
  start: number,
  end: number,
  xOf: (index: number) => number,
  yOf: (price: number) => number,
  color: string,
  width: number,
  dash: number[] = [],
) {
  ctx.beginPath()
  ctx.strokeStyle = color
  ctx.lineWidth = width
  ctx.setLineDash(dash)
  let drawing = false
  for (let index = start; index < end; index += 1) {
    const value = series[index]
    if (value == null || !Number.isFinite(value)) {
      drawing = false
      continue
    }
    const x = xOf(index)
    const y = yOf(value)
    if (!drawing) {
      ctx.moveTo(x, y)
      drawing = true
    } else ctx.lineTo(x, y)
  }
  ctx.stroke()
  ctx.setLineDash([])
}

function strokeHyperAverage(
  ctx: CanvasRenderingContext2D,
  report: Simulation,
  start: number,
  end: number,
  xOf: (index: number) => number,
  yOf: (price: number) => number,
) {
  ctx.lineWidth = 1.6
  for (let index = start; index < end - 1; index += 1) {
    if (report.overlays.hyper_hide[index] || report.overlays.hyper_hide[index + 1]) continue
    const left = report.overlays.hyper_avg[index]
    const right = report.overlays.hyper_avg[index + 1]
    if (left == null || right == null) continue
    ctx.strokeStyle = report.overlays.hyper_os[index] === 1 ? "#2aabb8" : "#e24b4b"
    ctx.beginPath()
    ctx.moveTo(xOf(index), yOf(left))
    ctx.lineTo(xOf(index + 1), yOf(right))
    ctx.stroke()
  }
}
