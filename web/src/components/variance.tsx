import type { VarianceModel } from "@/lib/types";

/** Same validated series colors as the screen charts: frontier models blue, our trainee orange. */
const color = (m: VarianceModel) => (m.role === "trainee" ? "var(--series-2)" : "var(--series-1)");
const pct = (x: number) => `${Math.round(x * 100)}%`;

const BUCKETS = ["never", "1-24%", "25-49%", "50-74%", "75-99%", "always"] as const;
const LABEL: Record<(typeof BUCKETS)[number], string> = {
  never: "never",
  "1-24%": "1–24%",
  "25-49%": "25–49%",
  "50-74%": "50–74%",
  "75-99%": "75–99%",
  always: "always",
};

/** Buckets that hold tasks a model can learn from: labs keep 2–70% per try; our trainee learns from anything but never/always. */
function useful(m: VarianceModel, b: (typeof BUCKETS)[number]) {
  if (b === "never" || b === "always") return false;
  return m.role === "trainee" || b !== "75-99%";
}

function Spread({ m }: { m: VarianceModel }) {
  const o = m.overall;
  const max = Math.max(...BUCKETS.map((b) => o.buckets[b] ?? 0), 1);
  return (
    <div className="flex flex-col gap-2 rounded-[10px] border border-border bg-card px-3.5 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="flex items-center gap-2 text-[13px] font-semibold">
          <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: color(m) }} />
          {m.label}
        </span>
        <span className="text-[11.5px] text-muted">
          {o.tasks} tasks · mean {pct(o.mean)} · in band <b className="text-foreground">{o.in_band}</b> (
          {pct(o.in_band / o.tasks)}) · p(1−p) {o.grpo_variance.toFixed(3)}
        </span>
      </div>
      <div className="flex h-28 items-end gap-[2px]">
        {BUCKETS.map((b) => {
          const v = o.buckets[b] ?? 0;
          return (
            <div
              key={b}
              className={`flex h-full flex-1 flex-col justify-end ${useful(m, b) ? "rounded-t-sm bg-foreground/[0.06]" : ""}`}
              title={`${m.label}: ${v} of ${o.tasks} tasks solved ${LABEL[b]} of tries`}
            >
              <span className="mb-0.5 text-center text-[10.5px] tabular-nums">{v || ""}</span>
              <div
                className="mx-auto w-[70%] rounded-t-[4px]"
                style={{ height: `${(v / max) * 78}%`, minHeight: v ? 2 : 0, background: color(m) }}
              />
            </div>
          );
        })}
      </div>
      <div className="flex gap-[2px] text-[10.5px] text-muted">
        {BUCKETS.map((b) => (
          <span key={b} className="flex-1 text-center">
            {LABEL[b]}
          </span>
        ))}
      </div>
      <div className="text-center text-[10.5px] text-muted">
        share of tries solved, per task · shaded: {m.role === "trainee" ? "some tries pass, some fail" : "the labs' 2–70% band"}
      </div>
    </div>
  );
}

export function VarianceResults({ models }: { models: VarianceModel[] }) {
  const tiers = ["0 traps", "1 trap", "2+ traps"];
  return (
    <div className="flex flex-col gap-4">
      <ul className="ml-4 list-disc text-[13px] leading-relaxed">
        <li>
          For our trainee the spread is there: 42% of Qwen&apos;s tasks are solved on some tries and not others, which is
          what GRPO learns from.
        </li>
        <li>
          Difficulty follows the number of traps a task stacks, and that is known before any model runs. Claude Haiku
          slips only when traps stack; Claude Sonnet slips only on walls that span storeys (one task in the labs&apos; band,
          4 of 6 tries).
        </li>
        <li>
          Train and dev buildings only. Nothing trains on the test buildings; 15 of their 143 tasks were screened before
          the building split existed or before a building moved to test.
        </li>
      </ul>
      <div className="grid gap-2 md:grid-cols-3">
        {models.map((m) => (
          <Spread key={m.id} m={m} />
        ))}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[520px] border-collapse text-[12.5px]">
          <thead>
            <tr className="border-b border-border text-left text-muted">
              <th className="px-2 py-1.5 font-medium">Mean solved, by traps in the task</th>
              {tiers.map((t) => (
                <th key={t} className="px-2 py-1.5 font-medium">
                  {t}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {models.map((m) => (
              <tr key={m.id} className="border-b border-border">
                <td className="px-2 py-1.5">{m.label}</td>
                {tiers.map((t) => {
                  const c = m.by_tier[t];
                  return (
                    <td key={t} className="px-2 py-1.5 tabular-nums">
                      {c ? `${pct(c.mean)} (${c.tasks} tasks)` : "–"}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
