import compareData from "@/data/phase5_compare.json";
import examplesData from "@/data/phase5_examples.json";

type Summary = { tasks: number; base: number; final: number; diff: number; ci95: [number, number]; gained: number; lost: number };
type Compare = {
  all?: Summary | null; trained_families?: Summary; other_families?: Summary;
  families?: Record<string, Summary | null>; tries?: { baseline: number; final: number };
};
type Beh = { tries: number; solved: number; turns: number; out_of_turns: number; answered: number; tokens: number };
type Try = { solved: boolean; turns: number; stop: string };
type Ex = { task: string; family: string; question: string; base: Try[]; trained: Try[]; change: number };
type Examples = {
  behaviour?: Record<string, { base: Beh | null; trained: Beh | null }>;
  gains?: Ex[]; losses?: Ex[]; counts?: { tasks_up: number; tasks_down: number; tasks_same: number };
};

const pct = (v: number) => `${(v * 100).toFixed(1)}%`;
const pp = (v: number) => `${v >= 0 ? "+" : ""}${(v * 100).toFixed(1)} pts`;
const tryText = (t: Try) => (t.solved ? "solved" : t.stop === "max_turns" ? "out of turns" : "wrong") + ` · ${t.turns}`;

function Verdict({ s }: { s: Summary }) {
  const sig = s.ci95[0] > 0 ? "better" : s.ci95[1] < 0 ? "worse" : "no clear change";
  const tone = sig === "better" ? "text-success" : sig === "worse" ? "text-danger" : "text-muted";
  return <span className={`text-[12px] font-medium ${tone}`}>{sig}</span>;
}

function Row({ name, s }: { name: string; s?: Summary | null }) {
  if (!s) {
    return (
      <tr className="border-b border-border text-muted">
        <td className="px-2 py-1.5">{name}</td>
        <td className="px-2 py-1.5 text-right" colSpan={6}>no paired tries</td>
      </tr>
    );
  }
  return (
    <tr className="border-b border-border">
      <td className="px-2 py-1.5">{name}</td>
      <td className="px-2 py-1.5 text-right tabular-nums">{s.tasks}</td>
      <td className="px-2 py-1.5 text-right tabular-nums">{pct(s.base)}</td>
      <td className="px-2 py-1.5 text-right tabular-nums font-semibold">{pct(s.final)}</td>
      <td className="px-2 py-1.5 text-right tabular-nums">{pp(s.diff)}</td>
      <td className="px-2 py-1.5 text-right tabular-nums text-muted">[{pp(s.ci95[0])}, {pp(s.ci95[1])}]</td>
      <td className="px-2 py-1.5"><Verdict s={s} /></td>
    </tr>
  );
}

/** The before/after on the held-out test buildings: base Qwen3.8-27B vs the GRPO-trained model. */
export function Phase5Results() {
  const c = compareData as unknown as Compare, e = examplesData as unknown as Examples;
  const fams = Object.entries(c.families ?? {}).filter(([, s]) => s);
  return (
    <section className="flex flex-col gap-4 rounded-[10px] border border-border bg-card px-4 py-3.5">
      <div>
        <h2 className="text-[15px] font-semibold">Results: base vs trained, held-out test buildings</h2>
        <p className="mt-1 text-[12.5px] text-muted">
          Per-try solve rate, averaged per task ({c.tries?.baseline ?? 0} base tries, {c.tries?.final ?? 0} trained tries). The
          difference is paired by task; the interval is a bootstrap over tasks. &ldquo;No clear change&rdquo; means the interval
          includes 0. Trained tries: the final test on both pods (66 other-family tasks x 1, 22 trained-family tasks x 2 on
          pod A, 55 x 2 on pod B) plus 76 tries the second pod ran on the update-4 checkpoint while training continued.
          One task (IF8-wbdg_office-12) has no trained try.
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[560px] border-collapse text-[12.5px]">
          <thead>
            <tr className="border-b border-border text-left text-muted">
              <th className="px-2 py-1 font-medium">Test tasks</th>
              <th className="px-2 py-1 text-right font-medium">Tasks</th>
              <th className="px-2 py-1 text-right font-medium">Base</th>
              <th className="px-2 py-1 text-right font-medium">Trained</th>
              <th className="px-2 py-1 text-right font-medium">Change</th>
              <th className="px-2 py-1 text-right font-medium">95% interval</th>
              <th className="px-2 py-1 font-medium">Verdict</th>
            </tr>
          </thead>
          <tbody>
            <Row name="Trained families (9)" s={c.trained_families} />
            <Row name="Other families" s={c.other_families} />
            <Row name="All test tasks" s={c.all} />
          </tbody>
        </table>
      </div>
      {e.behaviour ? (
        <div className="overflow-x-auto">
          <span className="text-[13px] font-semibold">Behaviour training aimed at: finishing within 20 turns</span>
          <table className="mt-1 w-full min-w-[560px] border-collapse text-[12.5px]">
            <thead>
              <tr className="border-b border-border text-left text-muted">
                <th className="px-2 py-1 font-medium">Group</th>
                <th className="px-2 py-1 font-medium">Model</th>
                <th className="px-2 py-1 text-right font-medium">Solved</th>
                <th className="px-2 py-1 text-right font-medium">Turns per episode</th>
                <th className="px-2 py-1 text-right font-medium">Ran out of turns</th>
                <th className="px-2 py-1 text-right font-medium">Output tokens</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(e.behaviour).flatMap(([g, v]) =>
                (["base", "trained"] as const).map((who) =>
                  v[who] ? (
                    <tr key={g + who} className="border-b border-border">
                      <td className="px-2 py-1">{who === "base" ? g : ""}</td>
                      <td className="px-2 py-1">{who}</td>
                      <td className="px-2 py-1 text-right tabular-nums">{pct(v[who]!.solved)}</td>
                      <td className="px-2 py-1 text-right tabular-nums">{v[who]!.turns.toFixed(1)}</td>
                      <td className="px-2 py-1 text-right tabular-nums">{pct(v[who]!.out_of_turns)}</td>
                      <td className="px-2 py-1 text-right tabular-nums">{Math.round(v[who]!.tokens).toLocaleString()}</td>
                    </tr>
                  ) : null,
                ),
              )}
            </tbody>
          </table>
        </div>
      ) : null}
      {fams.length ? (
        <details className="text-[12.5px]">
          <summary className="cursor-pointer text-[13px] font-semibold">Per family</summary>
          <table className="mt-1 w-full min-w-[560px] border-collapse">
            <tbody>
              {fams.map(([f, s]) => <Row key={f} name={f} s={s} />)}
            </tbody>
          </table>
        </details>
      ) : null}
      {e.gains?.length || e.losses?.length ? (
        <div className="flex flex-col gap-2">
          <span className="text-[13px] font-semibold">
            Tasks that moved most ({e.counts?.tasks_up} up, {e.counts?.tasks_down} down, {e.counts?.tasks_same} unchanged)
          </span>
          <p className="text-[12px] text-muted">
            Each try: outcome · turns used. A task moving by one or two tries is within noise; read these next to the interval above.
          </p>
          <div className="grid gap-3 md:grid-cols-2">
            {([["Up", e.gains], ["Down", e.losses]] as const).map(([title, rows]) => (
              <div key={title} className="flex flex-col gap-1.5">
                <span className="text-[12.5px] font-semibold">{title}</span>
                {(rows ?? []).map((r) => (
                  <div key={r.task} className="rounded-md border border-border px-2.5 py-1.5 text-[12px]">
                    <div className="font-mono text-[11.5px]">{r.task}</div>
                    <div className="text-muted">base: {r.base.map(tryText).join("; ")}</div>
                    <div>trained: {r.trained.map(tryText).join("; ")}</div>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}
