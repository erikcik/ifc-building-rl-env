import type { Screen, ScreenFamily, ScreenModel, ScreenRound } from "@/lib/types";

/** Series colors (validated: blue/orange, adjacent CVD ΔE ≥ 26 in both modes). Values live in globals.css. */
const SERIES = ["var(--series-1)", "var(--series-2)"];

/** A model keeps its color in every round: frontier blue, Qwen (our trainee) orange. */
const color = (m: ScreenModel) => SERIES[m.id.startsWith("qwen") ? 1 : 0];

const pct = (x: number) => `${Math.round(x * 100)}%`;

function range(s?: string): [number, number] | null {
  const m = s?.match(/(\d+)\D+(\d+)/);
  return m ? [Number(m[1]), Number(m[2])] : null;
}

/** Tries that teach: for a lab's frontier model 2–70% per try; for our own model anything but 0 or all. */
function band(m: ScreenModel): [number, number] {
  return m.id.startsWith("qwen") ? [1, m.tries - 1] : [1, Math.floor(0.7 * m.tries)];
}

function Legend({ models, showPred }: { models: ScreenModel[]; showPred: boolean }) {
  return (
    <div className="flex flex-wrap items-center gap-4 text-xs text-muted">
      {models.map((m) => (
        <span key={m.id} className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: color(m) }} />
          {m.label}
        </span>
      ))}
      {showPred ? (
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-4 rounded-sm bg-foreground/10" />
          predicted range (Phase 2)
        </span>
      ) : null}
    </div>
  );
}

function FamilyBars({ models, families }: { models: ScreenModel[]; families: ScreenFamily[] }) {
  return (
    <div className="flex flex-col gap-3">
      {families.map((f) => (
        <div key={f.code} className="grid grid-cols-[96px_1fr] items-center gap-3 sm:grid-cols-[150px_1fr]">
          <div className="text-xs">
            <b>{f.code}</b> <span className="text-muted">{f.name}</span>
          </div>
          <div className="flex flex-col gap-1">
            {models.map((m) => {
              const c = m.by_family[f.code];
              if (!c) return <div key={m.id} className="h-4 text-[11px] text-muted">no tasks</div>;
              const pred = range(f.pred?.[m.id]);
              const x = c.pass_rate * 100;
              return (
                <div
                  key={m.id}
                  className="relative h-4"
                  title={`${m.label} · ${f.code}: ${pct(c.pass_rate)} of tries solved (${c.tasks} tasks × ${c.tries} tries)${pred ? `; predicted ${pred[0]}–${pred[1]}%` : ""}`}
                >
                  {pred ? (
                    <div className="absolute inset-y-0 rounded-sm bg-foreground/10" style={{ left: `${pred[0]}%`, width: `${pred[1] - pred[0]}%` }} />
                  ) : null}
                  <div className="absolute left-0 top-[3px] h-2.5 rounded-r-[4px]" style={{ width: `${Math.max(x, 0.5)}%`, background: color(m) }} />
                  <span
                    className="absolute top-0 text-[11px] leading-4 tabular-nums"
                    style={x > 86 ? { right: `${100 - x + 1}%` } : { left: `calc(${x}% + 4px)` }}
                  >
                    {pct(c.pass_rate)}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      ))}
      <div className="grid grid-cols-[96px_1fr] gap-3 text-[11px] text-muted sm:grid-cols-[150px_1fr]">
        <span />
        <div className="flex justify-between tabular-nums">
          <span>0%</span>
          <span>50%</span>
          <span>100%</span>
        </div>
      </div>
    </div>
  );
}

function Histogram({ model }: { model: ScreenModel }) {
  const h = model.overall.hist;
  const [lo, hi] = band(model);
  const max = Math.max(...h, 1);
  return (
    <div className="rounded-[10px] border border-border bg-card px-3.5 py-3">
      <div className="mb-2 flex items-baseline justify-between gap-2 text-xs">
        <span className="font-semibold">{model.label}</span>
        <span className="text-muted">
          useful: {lo}–{hi} of {model.tries}
        </span>
      </div>
      <div className="flex h-28 items-end gap-[2px]">
        {h.map((v, k) => (
          <div
            key={k}
            className={`flex h-full flex-1 flex-col justify-end ${k >= lo && k <= hi ? "rounded-t-sm bg-foreground/[0.06]" : ""}`}
            title={`${v} tasks solved ${k} of ${model.tries} times`}
          >
            <span className="mb-0.5 text-center text-[10.5px] tabular-nums">{v || ""}</span>
            <div className="mx-auto w-[70%] rounded-t-[4px]" style={{ height: `${(v / max) * 78}%`, background: color(model) }} />
          </div>
        ))}
      </div>
      <div className="mt-1 flex gap-[2px] text-[10.5px] text-muted">
        {h.map((_, k) => (
          <span key={k} className="flex-1 text-center tabular-nums">
            {k}
          </span>
        ))}
      </div>
      <div className="mt-1 text-center text-[10.5px] text-muted">times solved out of {model.tries}</div>
    </div>
  );
}

function Tiles({ m }: { m: ScreenModel }) {
  const o = m.overall;
  const [lo, hi] = band(m);
  const useful = o.hist.slice(lo, hi + 1).reduce((a, b) => a + b, 0);
  const items: [string, string][] = [
    [pct(o.pass_rate), "of all tries solved"],
    [`${useful} / ${o.tasks}`, "tasks in the useful band"],
    [`${o.always} / ${o.tasks}`, "tasks solved every time"],
    [`$${m.cost_usd.toFixed(2)}`, `${(o.tasks * o.tries).toLocaleString()} tries`],
  ];
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center gap-2 text-[13px] font-medium">
        <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: color(m) }} />
        {m.label}
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {items.map(([n, l]) => (
          <div key={l} className="rounded-[10px] border border-border bg-card px-3 py-2.5">
            <div className="text-lg font-semibold tabular-nums">{n}</div>
            <div className="text-[11.5px] text-muted">{l}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

function Round({ round }: { round: ScreenRound }) {
  const showPred = round.families.some((f) => f.pred);
  return (
    <div className="flex flex-col gap-4 rounded-[10px] border border-border px-4 py-4">
      <h3 className="text-sm font-semibold">{round.title}</h3>
      {round.notes?.length ? (
        <ul className="ml-4 list-disc text-[13px] leading-relaxed">
          {round.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      ) : null}
      {round.models.map((m) => (
        <Tiles key={m.id} m={m} />
      ))}
      <div className="flex flex-col gap-3">
        <div className="text-[13px] font-medium">Share of tries solved, by family</div>
        <Legend models={round.models} showPred={showPred} />
        <FamilyBars models={round.models} families={round.families} />
      </div>
      <div className="flex flex-col gap-2">
        <div className="text-[13px] font-medium">How often each task was solved</div>
        <div className="grid gap-2 sm:grid-cols-2">
          {round.models.map((m) => (
            <Histogram key={m.id} model={m} />
          ))}
        </div>
      </div>
      <details className="text-xs">
        <summary className="cursor-pointer text-muted">Table view</summary>
        <div className="overflow-x-auto">
          <table className="mt-2 w-full min-w-[520px] border-collapse text-[12px]">
            <thead>
              <tr className="border-b border-border text-left text-muted">
                <th className="px-2 py-1 font-medium">Family</th>
                {round.models.map((m) => (
                  <th key={m.id} className="px-2 py-1 font-medium">
                    {m.label}: solved · never · always · tasks
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {round.families.map((f) => (
                <tr key={f.code} className="border-b border-border">
                  <td className="px-2 py-1">
                    {f.code} {f.name}
                  </td>
                  {round.models.map((m) => {
                    const c = m.by_family[f.code];
                    return (
                      <td key={m.id} className="px-2 py-1 tabular-nums">
                        {c ? `${pct(c.pass_rate)} · ${c.zero} · ${c.always} · ${c.tasks}` : "–"}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}

export function ScreenResults({ screen }: { screen: Screen }) {
  return (
    <div className="flex flex-col gap-4">
      {screen.notes.length ? (
        <ul className="ml-4 list-disc text-[13px] leading-relaxed">
          {screen.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      ) : null}
      {screen.rounds.map((r) => (
        <Round key={r.id} round={r} />
      ))}
      <p className="text-[12px] text-muted">
        A task teaches RL only when some tries pass and some fail. For a lab&apos;s frontier model that means a per-try
        rate between 2% and 70%; for training our own model, anything except never or always.
      </p>
    </div>
  );
}
