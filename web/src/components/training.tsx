import type { Metrics as SnapMetrics, Pipeline as SnapPipeline, StageState } from "@/lib/snapshot";

type Row = Record<string, number | string>;
type Metrics = {
  status: string;
  config?: Record<string, unknown>;
  step?: number;
  started?: number;
  ended?: number;
  updated?: number;
  error?: string;
  train?: Row[];
  eval?: Row[];
  pulled?: number;
};

/** Every curve this page plots, and what it tells you. Keys are TRL's log names; eval rows carry an eval_ prefix. */
export const PANELS: { title: string; note: string; train?: string[]; dev?: string[]; pct?: boolean }[] = [
  { title: "Loss", note: "GRPO policy loss per step. In RL it does not fall steadily like a supervised loss; read it with the reward. Dev runs report solve rate, not loss: the GRPO loss on held-out rollouts is near 0 by construction and would need one 64-episode forward pass that does not fit beside the model.", train: ["loss"], dev: ["eval_loss"] },
  { title: "Solve rate", note: "share of rollouts graded correct: training batch (train) and dev buildings the model never trains on (dev). The main learning curve.", train: ["reward", "rewards/correct/mean"], dev: ["eval_reward", "eval_rewards/correct/mean"], pct: true },
  { title: "Reward spread", note: "std of rewards in the batch, and the share of task groups whose 8 tries all agree (no learning signal).", train: ["reward_std"], dev: ["frac_reward_zero_std"] },
  { title: "KL to the base model", note: "how far the adapter has moved the policy from Qwen3.8-27B", train: ["kl"], dev: ["eval_kl"] },
  { title: "Entropy", note: "how much the model still explores; a collapse toward 0 is a warning sign", train: ["entropy"], dev: ["eval_entropy"] },
  { title: "Completion length (tokens)", note: "model tokens per episode, all turns (tool output not counted)", train: ["completions/mean_length"], dev: ["eval_completions/mean_length"] },
  { title: "Cut off by the length limit", note: "share of episodes that hit the token budget before answering", train: ["completions/clipped_ratio"], dev: ["eval_completions/clipped_ratio"], pct: true },
  { title: "Tool calls per episode", note: "how many bash/edit calls an episode makes", train: ["tools/call_frequency"], dev: ["eval_tools/call_frequency"] },
  { title: "Failed tool calls", note: "share of tool calls that errored (unknown tool, exception)", train: ["tools/failure_frequency"], dev: ["eval_tools/failure_frequency"], pct: true },
  { title: "Gradient norm", note: "size of each update", train: ["grad_norm"] },
  { title: "Step time (s)", note: "wall-clock seconds per optimizer step", train: ["step_time"] },
];

const COLORS = { train: "var(--series-1)", dev: "var(--series-2)" };

function pick(rows: Row[] | undefined, keys: string[] | undefined) {
  if (!rows || !keys) return { key: null as string | null, pts: [] as [number, number][] };
  for (const k of keys) {
    const pts = rows.filter((r) => typeof r[k] === "number").map((r) => [Number(r.step), Number(r[k])] as [number, number]);
    if (pts.length) return { key: k, pts };
  }
  return { key: null, pts: [] };
}

function fmt(v: number, pct?: boolean) {
  if (pct) return `${(v * 100).toFixed(v < 0.1 ? 1 : 0)}%`;
  const a = Math.abs(v);
  return a >= 1000 ? v.toFixed(0) : a >= 10 ? v.toFixed(1) : a >= 0.01 ? v.toFixed(3) : v.toExponential(1);
}

function Chart({ panel, m }: { panel: (typeof PANELS)[number]; m: Metrics }) {
  const tr = pick(m.train, panel.train);
  const dv = panel.dev?.[0]?.startsWith("eval_") ? pick(m.eval, panel.dev) : pick(m.train, panel.dev);
  const series = [
    { name: panel.dev?.[0]?.startsWith("eval_") ? "train" : (tr.key ?? "train"), color: COLORS.train, ...tr },
    { name: panel.dev?.[0]?.startsWith("eval_") ? "dev" : (dv.key ?? "dev"), color: COLORS.dev, ...dv },
  ].filter((s) => s.pts.length);
  const W = 320, H = 130, L = 40, R = 8, T = 8, B = 20;
  const all = series.flatMap((s) => s.pts);
  return (
    <div className="flex flex-col gap-1.5 rounded-[10px] border border-border bg-card px-3 py-2.5">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[13px] font-semibold">{panel.title}</span>
        <span className="flex gap-2 text-[11px] text-muted">
          {series.map((s) => (
            <span key={s.name} className="inline-flex items-center gap-1">
              <span className="inline-block h-2 w-2 rounded-sm" style={{ background: s.color }} />
              {s.name} {fmt(s.pts[s.pts.length - 1][1], panel.pct)}
            </span>
          ))}
        </span>
      </div>
      {all.length === 0 ? (
        <div className="flex h-[130px] items-center justify-center text-[12px] text-muted">no data yet</div>
      ) : (
        (() => {
          const xs = all.map((p) => p[0]), ys = all.map((p) => p[1]);
          const x0 = Math.min(...xs), x1 = Math.max(...xs, x0 + 1);
          let y0 = Math.min(...ys), y1 = Math.max(...ys);
          if (panel.pct) { y0 = Math.min(0, y0); y1 = Math.max(y1, 0.05); }
          if (y1 - y0 < 1e-9) { y1 += 1e-6 + Math.abs(y1) * 0.05; y0 -= Math.abs(y0) * 0.05; }
          const sx = (x: number) => L + ((x - x0) / (x1 - x0)) * (W - L - R);
          const sy = (y: number) => T + (1 - (y - y0) / (y1 - y0)) * (H - T - B);
          return (
            <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`${panel.title} by step`}>
              {[y0, (y0 + y1) / 2, y1].map((v, i) => (
                <g key={i}>
                  <line x1={L} x2={W - R} y1={sy(v)} y2={sy(v)} stroke="var(--border)" strokeWidth={1} />
                  <text x={L - 4} y={sy(v) + 3} textAnchor="end" fontSize={9} fill="var(--muted)">{fmt(v, panel.pct)}</text>
                </g>
              ))}
              <text x={L} y={H - 4} fontSize={9} fill="var(--muted)">step {x0}</text>
              <text x={W - R} y={H - 4} fontSize={9} fill="var(--muted)" textAnchor="end">step {x1}</text>
              {series.map((s) => (
                <g key={s.name}>
                  <polyline fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round"
                    points={s.pts.map(([x, y]) => `${sx(x)},${sy(y)}`).join(" ")} />
                  {s.pts.length <= 40
                    ? s.pts.map(([x, y]) => (
                        <circle key={`${x}`} cx={sx(x)} cy={sy(y)} r={2.6} fill={s.color} stroke="var(--card)" strokeWidth={1.2}>
                          <title>{`${s.name} · step ${x}: ${fmt(y, panel.pct)}`}</title>
                        </circle>
                      ))
                    : null}
                </g>
              ))}
            </svg>
          );
        })()
      )}
      <div className="text-[11px] leading-snug text-muted">{panel.note}</div>
    </div>
  );
}

export type EvalProgress = {
  done: number; solved: number; mean_turns: number | null; stops: Record<string, number>;
  started: string | null; last: string | null; summary: string | null;
};
type CurvePoint = SnapPipeline["curve"][number];

/** Test solve rate on the 77 trained-family test tasks: base, after 2 updates, after 4 updates (the final weights). */
function TestCurve({ pts }: { pts: CurvePoint[] }) {
  const W = 520, H = 170, L = 44, R = 16, T = 22, B = 34;
  const slots = ["base", "after 2 updates", "after 4 updates (final)"];
  const sx = (i: number) => L + (i / (slots.length - 1)) * (W - L - R);
  const rates = pts.map((p) => p.solved / p.tries);
  const y1 = Math.max(0.3, ...rates.map((r) => Math.ceil((r + 0.05) * 10) / 10));
  const sy = (v: number) => T + (1 - v / y1) * (H - T - B);
  const placed = pts.map((p) => ({ ...p, x: sx(Math.max(0, slots.indexOf(p.label))), y: sy(p.solved / p.tries) }));
  return (
    <div className="flex flex-col gap-1.5 rounded-[10px] border border-border px-3 py-2.5">
      <span className="text-[13px] font-semibold">Test solve rate on the 77 trained-family tasks</span>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full max-w-[640px]" role="img"
        aria-label={`Test solve rate: ${placed.map((p) => `${p.label} ${Math.round((p.solved / p.tries) * 100)}%`).join(", ")}`}>
        {[0, y1 / 2, y1].map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={sy(v)} y2={sy(v)} stroke="var(--border)" strokeWidth={1} />
            <text x={L - 6} y={sy(v) + 3} textAnchor="end" fontSize={10} fill="var(--muted)">{Math.round(v * 100)}%</text>
          </g>
        ))}
        {slots.map((s, i) => (
          <text key={s} x={sx(i)} y={H - 12} textAnchor="middle" fontSize={10} fill="var(--muted)">{s}</text>
        ))}
        <polyline fill="none" stroke="var(--series-1)" strokeWidth={2} strokeLinejoin="round"
          points={placed.map((p) => `${p.x},${p.y}`).join(" ")} />
        {placed.map((p) => (
          <g key={p.label}>
            <circle cx={p.x} cy={p.y} r={5} fill="var(--series-1)" stroke="var(--series-1)" strokeWidth={2}>
              <title>{`${p.label}: ${p.solved} of ${p.tries} tries solved`}</title>
            </circle>
            <text x={p.x} y={p.y - 10} textAnchor="middle" fontSize={11} fontWeight={600} fill="var(--foreground)">
              {Math.round((p.solved / p.tries) * 100)}%
            </text>
          </g>
        ))}
      </svg>
      <span className="text-[11.5px] leading-snug text-muted">
        Held-out test buildings the model never trains on. Base: 2 tries per task ({pts[0]?.tries} tries); after 2 updates:
        1 try ({pts[1]?.tries}); after 4 updates: the checkpoint&apos;s 1 try pooled with pod A&apos;s final share ({pts[2]?.tries}).
        Per-try counts, so they differ slightly from the per-task averages in the results table.
      </span>
    </div>
  );
}

const secs = (t: string | null) => (t ? t.split(":").reduce((a, x) => a * 60 + Number(x), 0) : null);

const STATE_STYLE: Record<StageState, string> = {
  waiting: "border-border text-muted",
  running: "border-[var(--series-1)] text-[var(--series-1)]",
  done: "border-success text-success",
  failed: "border-danger text-danger",
  stopped: "border-border text-muted",
};

function EvalBar({ p, total }: { p: EvalProgress; total: number }) {
  const s0 = secs(p.started), s1 = secs(p.last);
  const mins = s0 !== null && s1 !== null && s1 > s0 ? (s1 - s0) / 60 : null;
  const rate = mins ? p.done / mins : null;
  const outOfTurns = p.stops["max_turns"] ?? 0;
  return (
    <div className="flex flex-col gap-1.5">
      <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--border)]" role="progressbar"
        aria-valuenow={p.done} aria-valuemax={total} aria-label="episodes finished">
        <div className="h-full rounded-full bg-[var(--series-1)]" style={{ width: `${Math.min(100, (p.done / total) * 100)}%` }} />
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-0.5 text-[12.5px]">
        <span><b>{p.done}</b> of {total} episodes finished</span>
        <span><b>{p.solved}</b> solved ({p.done ? Math.round((p.solved / p.done) * 100) : 0}%)</span>
        <span>{outOfTurns} ran out of turns (20)</span>
        {p.mean_turns ? <span>{p.mean_turns.toFixed(1)} turns per episode on average</span> : null}
        {rate ? <span>{rate.toFixed(1)} episodes/min</span> : null}
      </div>
    </div>
  );
}

/** What ran on the two pods, in order, from the snapshot of their logs taken before they were deleted. */
export function PipelineStatus({ p }: { p: SnapPipeline }) {
  return (
    <section className="flex flex-col gap-3 rounded-[10px] border border-border bg-card px-4 py-3.5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[15px] font-semibold">What ran on the pods</h2>
        <span className="text-[11.5px] text-muted">{p.plan.gpu} · from the pods&apos; logs, saved before deletion</span>
      </div>
      {p.curve && p.curve.length ? <TestCurve pts={p.curve} /> : null}
      <ol className="flex flex-col gap-3">
        {p.stages.map((s, i) => (
          <li key={s.key} className="flex flex-col gap-1.5 border-t border-border pt-3 first:border-t-0 first:pt-0">
            <div className="flex flex-wrap items-baseline gap-2">
              <span className={`rounded-full border px-2 py-px text-[11px] font-medium ${STATE_STYLE[s.state]}`}>{s.state}</span>
              <span className="text-[14px] font-semibold">{i + 1}. {s.title}</span>
              <span className="text-[12.5px] text-muted">{s.what}</span>
            </div>
            {s.progress && s.total ? <EvalBar p={s.progress} total={s.total} /> : null}
            {s.progress?.summary ? <div className="font-mono text-[11.5px] text-muted">{s.progress.summary}</div> : null}
            {s.key === "train" && s.status ? (
              <div className="text-[12.5px]">
                Trainer: <b>{String(s.status.status)}</b>
                {s.status.step !== undefined ? <> · step <b>{String(s.status.step)}</b></> : null}
              </div>
            ) : null}
            {s.key === "train" && s.log?.length ? (
              <pre className="overflow-x-auto rounded-md bg-code px-2.5 py-2 font-mono text-[11px] leading-relaxed">
                {s.log.join("\n")}
              </pre>
            ) : null}
          </li>
        ))}
      </ol>
      {p.chain?.length ? (
        <div className="flex flex-col gap-1">
          <span className="text-[12px] font-semibold">After training (merge, serve, final test)</span>
          <pre className="overflow-x-auto rounded-md bg-code px-2.5 py-2 font-mono text-[11px] leading-relaxed">
            {p.chain.join("\n")}
          </pre>
        </div>
      ) : null}
      <p className="text-[12px] text-muted">{p.plan.note}</p>
    </section>
  );
}

export function TrainingStatus({ snap }: { snap: SnapMetrics }) {
  const m: Metrics = snap;
  const c = (m.config ?? {}) as Record<string, unknown>;
  const step = m.step ?? 0, max = Number(c.max_steps ?? 0);
  const elapsed = m.started ? ((m.ended ?? m.updated ?? m.started) - m.started) / 60 : 0;
  const latest = m.train?.length ? m.train[m.train.length - 1] : null;
  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-[10px] border border-border bg-card px-4 py-3 text-[13px]">
        <div className="flex flex-col gap-1">
          <span>
            Trainer: <b>{m.status}</b> after <b>{step}</b> updates
            {max && step < max ? ` (${max} planned; stopped at the time limit)` : ""} · {elapsed ? `${elapsed.toFixed(0)} min` : ""} ·{" "}
            {m.train?.length ?? 0} log lines
          </span>
          {Object.keys(c).length ? (
            <span className="text-[12px] text-muted">
              {String(c.model)} · LoRA r={String(c.lora_r)} · {String(c.tasks_per_step)} tasks × {String(c.num_generations)} tries per batch ·{" "}
              {String(c.num_iterations ?? 1)} updates per batch · thinking {String(c.thinking)} · up to {String(c.max_turns)} turns · lr{" "}
              {String(c.learning_rate)} · KL β {String(c.beta)} · {String(c.train_tasks)} train tasks
              {Number(c.eval_every) ? `, dev evaluation every ${String(c.eval_every)} steps` : ", no dev evaluation during training"}
            </span>
          ) : null}
          <span className="text-[12px] text-muted">
            Updates 2 and 4 are the second pass over the batch generated for updates 1 and 3, so they log no reward.
          </span>
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {PANELS.map((p) => (
          <Chart key={p.title} panel={p} m={m} />
        ))}
      </div>
      {latest ? (
        <details className="text-[12.5px]">
          <summary className="cursor-pointer text-[13px] font-semibold">Every metric at the latest step (table view)</summary>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full min-w-[480px] border-collapse">
              <tbody>
                {Object.entries(latest)
                  .filter(([k]) => k !== "kind")
                  .map(([k, v]) => (
                    <tr key={k} className="border-b border-border">
                      <td className="px-2 py-1 font-mono text-[11.5px]">{k}</td>
                      <td className="px-2 py-1 tabular-nums">{typeof v === "number" ? fmt(v) : String(v)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}
    </div>
  );
}
