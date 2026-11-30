export type Candle = {
  time: string
  open: number
  high: number
  low: number
  close: number
}

export type Trade = {
  id: number
  side: string
  qty: number
  entry_time: string
  entry_price: number
  exit_time: string | null
  exit_price: number | null
  exit_reason: string | null
  pnl: number | null
  intrabar_ambiguity: boolean
  status: string
}

export type LedgerEvent = {
  type: string
  time: string
  text: string
  bar_index: number
}

export type GuardedPreview = {
  trade_id: number
  accepted: boolean
  reason: string
  lots: string | null
  units: string | null
  actual_risk_cash: string | null
  binding_constraint: string | null
  instrument: string
  transmission: string
  qty_submitted: null
}

export type ProvisionalTouch = {
  bar_index: number
  time: string
  kind: string
  price: number
  band: number
  text: string
  order: boolean
}

export type Simulation = {
  banner: string
  data_origin: "synthetic" | "user_csv"
  data_label: string
  synthetic: boolean
  orders_disarmed: boolean
  broker_transmission_enabled: boolean
  profile: string
  params: {
    h: number
    mult: number
    buffer_points: number
    stop_loss_pct: number
    stop_loss_meaning: string
    qty_percent: number
    qty_meaning: string
    initial_capital: number
  }
  fill_model: {
    label: string
    spread_price: number
    slippage_price: number
    commission_per_side_per_unit: number
  }
  modifications: {
    enabled: boolean
    ema170_side: boolean
    hypertrend_alignment: boolean
    changes_signals: boolean
  }
  warmup: {
    first_band_index: number
    first_band_bar_number: number
    first_cross_index: number
    first_cross_bar_number: number
    bars_loaded: number
    cross_possible: boolean
  }
  latest_confirmed_candle: Candle
  next_evaluation: { earliest_open: string; text: string }
  account: {
    virtual_balance: number | null
    initial_capital: number
    closed_pnl: number | null
    max_drawdown_cash: number | null
    open_position: { side: number; qty: number; avg_price: number } | null
    accounting_note: string
  }
  candles: Candle[]
  bands: {
    estimate: (number | null)[]
    upper: (number | null)[]
    lower: (number | null)[]
    upper_color?: string
    lower_color?: string
    upper_meaning?: string
    lower_meaning?: string
  }
  repaint_bands?: {
    estimate: (number | null)[]
    upper: (number | null)[]
    lower: (number | null)[]
    label: string
  }
  provisional_touches?: ProvisionalTouch[]
  armable?: boolean
  arm_blockers?: string[]
  risk_proposal?: {
    starting_balance: string
    risk_fraction_per_trade: string
    atr_multiple: string
    stop_distance_price: string | null
    daily_loss_cap: string
    emergency_drawdown_from_start: string
    drawdown_is_a_guarantee: boolean
    optimized: boolean
    size: string
  }
  target_schedule?: {
    basis: string
    rates: string[]
    next_rate: string
    completed_trades: number
    example_only: { margin: string; targets: string[]; label: string }
    live_target_pnl: string | null
    reason: string
  }
  preflight?: {
    contacted: boolean
    ready_for_arming: boolean
    checks: { name: string; ok: boolean; detail: string }[]
  }
  studio?: { blocker: string; login_starts_bot: boolean; external_entrypoint: string }
  inactive_pine_reference?: { active: boolean; name: string; trade_count: number; note: string }
  entry_timeframe?: string
  htf?: {
    mode: string
    method: string
    method_note: string
    direction_1h: string
    direction_4h: string
    closed_1h_bars: number
    closed_4h_bars: number
    uses_forming_candle: boolean
  }
  overlays: {
    ema1585: (number | null)[]
    ema170: (number | null)[]
    ema100: (number | null)[]
    ema610: (number | null)[]
    hyper_avg: (number | null)[]
    hyper_upper: (number | null)[]
    hyper_lower: (number | null)[]
    hyper_os: (number | null)[]
    hyper_hide: boolean[]
  }
  trades: Trade[]
  ledger: LedgerEvent[]
  guarded_preview: GuardedPreview[]
  assumptions: string[]
  broker_differences: string[]
  gates: {
    connection: string
    orders_disarmed: boolean
    kill_switch_engaged_for_broker: boolean
    arming_available: boolean
  }
}

export type PaperSession = {
  ok: boolean
  connection: string
  kill_switch: boolean
  orders_disarmed: boolean
  bars: number
  applied: number
  entry_gates: number
  halted: string | null
  event_count: number
  error?: string
}
