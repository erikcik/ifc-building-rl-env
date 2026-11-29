"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { ExplorerIndex, TaskDetail, TaskRow, Trial } from "@/lib/explorer-types";

const box = "rounded-[10px] border border-border bg-card";
const PAGE = 50;
const pct = (a: number, b: number) => (b ? `${Math.round((100 * a) / b)}%` : "–");
const n = (x: number) => x.toLocaleString("en-US");

type Outcome = "all" | "tried" | "untried" | "always" | "mixed" | "never";

function useHashTask(): [string | null, (f: string | null) => void, number | null] {
  const [file, setFile] = useState<string | null>(null);
  const [trial, setTrial] = useState<number | null>(null);
  useEffect(() => {
    const read = () => {
      const m = window.location.hash.match(/^#task=([^&]+)(?:&trial=(\d+))?$/);
      setFile(m ? decodeURIComponent(m[1]) : null);
      setTrial(m && m[2] ? Number(m[2]) : null);
    };
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);
  const go = useCallback((f: string | null) => {
    if (f) window.location.hash = `task=${encodeURIComponent(f)}`;
    else history.pushState(null, "", window.location.pathname + window.location.search);
    if (!f) window.dispatchEvent(new HashChangeEvent("hashchange"));
    window.scrollTo({ top: 0 });
  }, []);
  return [file, go, trial];
}

export function TaskExplorer() {
  const [index, setIndex] = useState<ExplorerIndex | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [file, go, trial] = useHashTask();

  useEffect(() => {
    fetch("/explorer/index.json")
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`index.json: HTTP ${r.status}`))))
      .then(setIndex)
      .catch((e) => setError(String(e)));
  }, []);

  if (error)
    return (
      <p className="text-[13px] text-danger">
        Could not load the explorer data ({error}). Build it with <code>python scripts/dashboard/explorer.py</code>.
      </p>
    );
  if (!index) return <p className="text-[13px] text-muted">Loading tasks…</p>;
  return file ? (
    <TaskView file={file} index={index} back={() => go(null)} openTrial={trial} />
  ) : (
    <Overview index={index} open={go} />
  );
}

/* ------------------------------------------------------------------------------------------------ overview */

function Overview({ index, open }: { index: ExplorerIndex; open: (f: string) => void }) {
  const t = index.totals;
  const [world, setWorld] = useState<"all" | "ifc" | "swiss">("ifc");
  const [split, setSplit] = useState("all");
  const [family, setFamily] = useState("all");
  const [model, setModel] = useState("all");
  const [outcome, setOutcome] = useState<Outcome>("all");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);

  const families = useMemo(
    () =>
      [...new Set(index.tasks.filter((r) => world === "all" || r.world === world).map((r) => r.family))].sort(
        (a, b) => a.localeCompare(b, "en", { numeric: true }),
      ),
    [index, world],
  );
  const models = Object.keys(t.by_model).filter((m) => t.by_model[m].trials > 0);

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return index.tasks.filter((r) => {
      if (world !== "all" && r.world !== world) return false;
      if (split !== "all" && r.split !== split) return false;
      if (family !== "all" && r.family !== family) return false;
      if (model !== "all" && !r.by_model[model]) return false;
      const [tried, solved] = model === "all" ? [r.valid_trials, r.successes] : r.by_model[model] ?? [0, 0];
      if (outcome === "tried" && !tried) return false;
      if (outcome === "untried" && tried) return false;
      if (outcome === "always" && !(tried && solved === tried)) return false;
      if (outcome === "never" && !(tried && solved === 0)) return false;
      if (outcome === "mixed" && !(tried && solved > 0 && solved < tried)) return false;
      if (needle && !r.id.toLowerCase().includes(needle) && !r.question.toLowerCase().includes(needle) && !r.place.toLowerCase().includes(needle))
        return false;
      return true;
    });
  }, [index, world, split, family, model, outcome, q]);
  useEffect(() => setPage(0), [world, split, family, model, outcome, q]);
  const shown = rows.slice(page * PAGE, page * PAGE + PAGE);
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));

  const tiles: [string, string][] = [
    [n(t.tasks), `tasks created: ${n(t.tasks_by_world.ifc ?? 0)} IFC buildings, ${n(t.tasks_by_world.swiss ?? 0)} Swiss Dwellings`],
    [n(t.trials), `trials run (model attempts), ${n(t.valid_trials)} valid`],
    [n(t.valid_successes), `successes: ${pct(t.valid_successes, t.valid_trials)} of valid trials`],
    [n(t.tasks_with_trials), `tasks tried by at least one model, in ${t.runs} runs`],
  ];

  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        {tiles.map(([v, l]) => (
          <div key={l} className={`${box} px-3.5 py-3`}>
            <div className="text-[22px] font-semibold tabular-nums">{v}</div>
            <div className="text-xs text-muted">{l}</div>
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="overflow-x-auto">
          <h3 className="mb-1.5 text-[13px] font-semibold">Tasks by split</h3>
          <table className="w-full border-collapse text-[12.5px]">
            <thead>
              <tr className="border-b border-border text-left text-muted">
                {["World", "train", "dev", "test", "other"].map((h) => (
                  <th key={h} className="px-2 py-1 font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(t.tasks_by_split).map(([w, s]) => (
                <tr key={w} className="border-b border-border tabular-nums">
                  <td className="px-2 py-1">{w === "ifc" ? "IFC buildings" : "Swiss Dwellings"}</td>
                  <td className="px-2 py-1">{n(s.train ?? 0)}</td>
                  <td className="px-2 py-1">{n(s.dev ?? 0)}</td>
                  <td className="px-2 py-1">{n(s.test ?? 0)}</td>
                  <td className="px-2 py-1" title="tasks from an earlier task set that some run still refers to">
                    {n(s["-"] ?? 0)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="overflow-x-auto">
          <h3 className="mb-1.5 text-[13px] font-semibold">Trials by model (valid only)</h3>
          <table className="w-full border-collapse text-[12.5px]">
            <thead>
              <tr className="border-b border-border text-left text-muted">
                {["Model", "Trials", "Solved", "Rate"].map((h) => (
                  <th key={h} className="px-2 py-1 font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(t.by_model)
                .filter(([, v]) => v.trials)
                .sort((a, b) => b[1].trials - a[1].trials)
                .map(([m, v]) => (
                  <tr key={m} className="border-b border-border tabular-nums">
                    <td className="px-2 py-1">{m}</td>
                    <td className="px-2 py-1">{n(v.trials)}</td>
                    <td className="px-2 py-1">{n(v.successes)}</td>
                    <td className="px-2 py-1">{pct(v.successes, v.trials)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </div>

      <details className="text-[12.5px]">
        <summary className="cursor-pointer text-[13px] font-semibold">All {index.runs.length} runs</summary>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[760px] border-collapse">
            <thead>
              <tr className="border-b border-border text-left text-muted">
                {["Started (UTC)", "Run", "Model", "Turns", "Trials", "Solved", "Notes"].map((h) => (
                  <th key={h} className="px-2 py-1 font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {index.runs.map((r) => (
                <tr key={r.id} className="border-b border-border align-top">
                  <td className="whitespace-nowrap px-2 py-1 tabular-nums text-muted">
                    {r.started ? new Date(r.started * 1000).toISOString().slice(5, 16).replace("T", " ") : "–"}
                  </td>
                  <td className="px-2 py-1">
                    {r.label}
                    <div className="font-mono text-[11px] text-muted">
                      {r.round} · {r.id}
                    </div>
                  </td>
                  <td className="px-2 py-1">{r.model}</td>
                  <td className="px-2 py-1 tabular-nums">{r.max_turns ?? "–"}</td>
                  <td className="px-2 py-1 tabular-nums">{r.trials}</td>
                  <td className="px-2 py-1 tabular-nums">
                    {r.successes} ({pct(r.successes, r.trials)})
                  </td>
                  <td className="px-2 py-1 text-muted">{r.void.length ? `not counted: ${r.void.join("; ")}` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      <div className="flex flex-col gap-2">
        <h3 className="text-[13px] font-semibold">All tasks</h3>
        <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
          <Select label="World" value={world} set={(v) => { setWorld(v as typeof world); setFamily("all"); }}
            options={[["all", "All"], ["ifc", "IFC buildings"], ["swiss", "Swiss Dwellings"]]} />
          <Select label="Split" value={split} set={setSplit}
            options={[["all", "All"], ["train", "train"], ["dev", "dev"], ["test", "test"], ["-", "earlier set"]]} />
          <Select label="Family" value={family} set={setFamily}
            options={[["all", "All"], ...families.map((f) => [f, `${f} ${index.families[f] ?? ""}`] as [string, string])]} />
          <Select label="Model" value={model} set={setModel} options={[["all", "Any"], ...models.map((m) => [m, m] as [string, string])]} />
          <Select label="Outcome" value={outcome} set={(v) => setOutcome(v as Outcome)}
            options={[["all", "All"], ["tried", "Tried"], ["untried", "Never tried"], ["mixed", "Solved sometimes"],
              ["always", "Always solved"], ["never", "Never solved"]]} />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search id, question, building"
            aria-label="Search tasks"
            className="min-w-[200px] flex-1 rounded-md border border-border bg-card px-2.5 py-1.5"
          />
        </div>
        <div className="text-[12px] text-muted">
          {n(rows.length)} tasks match · {n(rows.reduce((a, r) => a + r.valid_trials, 0))} valid trials ·{" "}
          {n(rows.reduce((a, r) => a + r.successes, 0))} solved
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] border-collapse text-[12.5px]">
            <thead>
              <tr className="border-b border-border text-left text-muted">
                {["Task", "Family", "Building / site", "Split", "Question", "Trials", "Solved"].map((h) => (
                  <th key={h} className="px-2 py-1.5 font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <TaskRowView key={`${r.world}-${r.id}`} r={r} open={open} families={index.families} />
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex items-center justify-between text-[12.5px]">
          <button className="rounded-md border border-border px-2.5 py-1 disabled:opacity-40" disabled={page === 0}
            onClick={() => setPage((p) => p - 1)}>
            ← Previous
          </button>
          <span className="text-muted tabular-nums">
            page {page + 1} of {pages}
          </span>
          <button className="rounded-md border border-border px-2.5 py-1 disabled:opacity-40" disabled={page + 1 >= pages}
            onClick={() => setPage((p) => p + 1)}>
            Next →
          </button>
        </div>
      </div>
    </div>
  );
}

function Select({ label, value, set, options }: { label: string; value: string; set: (v: string) => void; options: [string, string][] }) {
  return (
    <label className="flex items-center gap-1.5">
      <span className="text-muted">{label}</span>
      <select value={value} onChange={(e) => set(e.target.value)} className="rounded-md border border-border bg-card px-2 py-1.5">
        {options.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
    </label>
  );
}

function TaskRowView({ r, open, families }: { r: TaskRow; open: (f: string) => void; families: Record<string, string> }) {
  return (
    <tr className="cursor-pointer border-b border-border align-top hover:bg-foreground/[0.03]" onClick={() => open(r.file)}>
      <td className="whitespace-nowrap px-2 py-1.5 font-mono text-[11.5px]">
        <a href={`#task=${encodeURIComponent(r.file)}`} onClick={(e) => e.stopPropagation()} className="underline-offset-2 hover:underline">
          {r.id}
        </a>
      </td>
      <td className="px-2 py-1.5">
        <b>{r.family}</b> <span className="text-muted">{families[r.family]}</span>
      </td>
      <td className="px-2 py-1.5">{r.place}</td>
      <td className="px-2 py-1.5">{r.split === "-" ? "earlier" : r.split}</td>
      <td className="max-w-[360px] px-2 py-1.5 text-muted">{r.question.length > 140 ? `${r.question.slice(0, 140)}…` : r.question}</td>
      <td className="px-2 py-1.5 tabular-nums">{r.valid_trials || "–"}</td>
      <td className="px-2 py-1.5 tabular-nums">{r.valid_trials ? `${r.successes} (${pct(r.successes, r.valid_trials)})` : "–"}</td>
    </tr>
  );
}

/* ------------------------------------------------------------------------------------------------ one task */

function TaskView({ file, back, openTrial }: { file: string; index: ExplorerIndex; back: () => void; openTrial: number | null }) {
  const [d, setD] = useState<TaskDetail | null>(null);
  const [prompts, setPrompts] = useState<Record<string, string> | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setD(null);
    fetch(`/explorer/tasks/${encodeURIComponent(file)}.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setD)
      .catch((e) => setError(String(e)));
    fetch("/explorer/prompts.json").then((r) => r.json()).then(setPrompts).catch(() => setPrompts({}));
  }, [file]);
  if (error) return <p className="text-[13px] text-danger">Could not load this task ({error}).</p>;
  if (!d) return <p className="text-[13px] text-muted">Loading task…</p>;
  const t = d.task;
  const valid = d.trials.filter((x) => x.valid && x.version === "current");
  const byModel: Record<string, [number, number]> = {};
  for (const x of valid) {
    byModel[x.model] ??= [0, 0];
    byModel[x.model][0] += 1;
    byModel[x.model][1] += x.reward === 1 ? 1 : 0;
  }
  const traps = t.meta?.traps ?? [];
  const shortcuts = (t.meta?.shortcuts ?? {}) as Record<string, unknown>;
  const otherMeta = Object.fromEntries(Object.entries(t.meta ?? {}).filter(([k]) => k !== "traps" && k !== "shortcuts"));
  const worldFile =
    t.world === "ifc"
      ? `data/ifc/${t.place}/arc.ifc  →  /workspace/model.ifc in the agent's sandbox`
      : `data/sites/site_${t.place.replace("site ", "")}.csv  →  /workspace/site.csv in the agent's sandbox`;

  return (
    <div className="flex flex-col gap-5">
      <div>
        <button onClick={back} className="text-[12.5px] text-muted hover:text-foreground">
          ← All tasks
        </button>
        <h2 className="mt-1 font-mono text-[17px] font-semibold">{t.id}</h2>
        <p className="text-[13px] text-muted">
          {t.world === "ifc" ? "IFC buildings" : `Swiss Dwellings ${t.variant}`} · {t.family.split("_")[0]} {d.family_name} ·{" "}
          {t.place} · split {t.split === "-" ? "earlier task set" : t.split} · answer type {t.answer_type}
        </p>
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {[
          [String(d.trials.length), "trials run on this task"],
          [String(valid.length), "valid trials (current wording)"],
          [String(valid.filter((x) => x.reward === 1).length), "successes"],
          [pct(valid.filter((x) => x.reward === 1).length, valid.length), "solved"],
        ].map(([v, l]) => (
          <div key={l} className={`${box} px-3 py-2.5`}>
            <div className="text-lg font-semibold tabular-nums">{v}</div>
            <div className="text-[11.5px] text-muted">{l}</div>
          </div>
        ))}
      </div>

      <section className="flex flex-col gap-2">
        <h3 className="text-[14px] font-semibold">Input context (what the model sees)</h3>
        <details className={`${box} px-3 py-2 text-[12.5px]`}>
          <summary className="cursor-pointer font-medium">System prompt with the conventions</summary>
          <pre className="mt-2 whitespace-pre-wrap font-mono text-[11.5px] leading-relaxed">{prompts?.[t.system_prompt] ?? "loading…"}</pre>
        </details>
        <div className={`${box} px-3 py-2 text-[13px]`}>
          <div className="text-[11.5px] text-muted">User message (the task)</div>
          <p className="mt-0.5 whitespace-pre-wrap">{t.question}</p>
        </div>
        <div className={`${box} px-3 py-2 text-[12.5px]`}>
          <div className="text-[11.5px] text-muted">World file staged in the sandbox</div>
          <code className="font-mono text-[12px]">{worldFile}</code>
        </div>
      </section>

      <section className="flex flex-col gap-2">
        <h3 className="text-[14px] font-semibold">Expected answer (computed by code, checked by an independent solver)</h3>
        <KeyView value={t.key} type={t.answer_type} />
        {traps.length ? (
          <div className="text-[12.5px]">
            <div className="text-muted">Traps in this task</div>
            <ul className="ml-4 list-disc">
              {traps.map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          </div>
        ) : null}
        {Object.keys(shortcuts).length ? (
          <div className="text-[12.5px]">
            <div className="text-muted">What a shortcut would answer (a model giving one of these fell for that trap)</div>
            <ul className="ml-4 list-disc">
              {Object.entries(shortcuts).map(([k, v]) => (
                <li key={k}>
                  {k}: <code className="font-mono text-[11.5px]">{fmt(v)}</code>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {Object.keys(otherMeta).length ? (
          <details className="text-[12px]">
            <summary className="cursor-pointer text-muted">Task metadata</summary>
            <pre className="mt-1 whitespace-pre-wrap font-mono text-[11.5px]">{JSON.stringify(otherMeta, null, 1)}</pre>
          </details>
        ) : null}
      </section>

      <section className="flex flex-col gap-2">
        <h3 className="text-[14px] font-semibold">Trials ({d.trials.length})</h3>
        {Object.keys(byModel).length ? (
          <div className="flex flex-wrap gap-2 text-[12.5px]">
            {Object.entries(byModel).map(([m, [a, b]]) => (
              <span key={m} className={`${box} px-2.5 py-1`}>
                {m}: <b>{b}</b>/{a} solved
              </span>
            ))}
          </div>
        ) : null}
        {d.trials.length === 0 ? <p className="text-[13px] text-muted">No model has been run on this task yet.</p> : null}
        {d.trials.map((x, i) => (
          <TrialView key={i} x={x} i={i} prompts={prompts} currentPrompt={t.system_prompt} file={file} open={openTrial === i + 1} />
        ))}
      </section>
    </div>
  );
}

function fmt(v: unknown): string {
  if (v === null || v === undefined) return "–";
  if (Array.isArray(v)) return v.length > 6 ? `${v.slice(0, 6).join(", ")} … (${v.length} ids)` : v.join(", ") || "none";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

function KeyView({ value, type }: { value: unknown; type: string }) {
  if (type === "record" && value && typeof value === "object") {
    return (
      <table className="w-fit border-collapse text-[12.5px]">
        <tbody>
          {Object.entries(value as Record<string, [string, unknown]>).map(([k, [t, v]]) => (
            <tr key={k} className="border-b border-border">
              <td className="px-2 py-1 font-mono">{k}</td>
              <td className="px-2 py-1 font-semibold tabular-nums">{String(v)}</td>
              <td className="px-2 py-1 text-muted">{t}</td>
            </tr>
          ))}
        </tbody>
      </table>
    );
  }
  return (
    <div className={`${box} w-fit max-w-full px-3 py-2 font-mono text-[12.5px] font-semibold`}>
      {Array.isArray(value) ? (value.length ? value.join(", ") : "none") : JSON.stringify(value)}
    </div>
  );
}

function TrialView({ x, i, prompts, currentPrompt, file, open }: {
  x: Trial; i: number; prompts: Record<string, string> | null; currentPrompt: string; file: string; open: boolean;
}) {
  useEffect(() => {
    if (open) document.getElementById(`trial-${i + 1}`)?.scrollIntoView({ block: "start" });
  }, [open, i]);
  const outcome = x.reward === 1 ? "✓ solved" : x.answer === null ? "– no answer" : "✗ wrong";
  const tone = x.reward === 1 ? "text-success" : "text-danger";
  return (
    <details id={`trial-${i + 1}`} open={open || undefined} className={`${box} px-3 py-2 text-[12.5px]`}>
      <summary className="cursor-pointer">
        <a href={`#task=${encodeURIComponent(file)}&trial=${i + 1}`} className="font-mono text-muted hover:underline"
          title="link to this trial" onClick={(e) => e.stopPropagation()}>#{i + 1}</a> <b>{x.model}</b> · <span className={tone}>{outcome}</span> · {x.turns} turns
        {x.max_turns ? ` of ${x.max_turns}` : ""} · {x.tokens_out ? `${n(x.tokens_out)} tokens out` : ""}
        {x.seconds ? ` · ${Math.round(x.seconds)} s` : ""} · <span className="text-muted">{x.run_label}</span>
        {!x.valid ? <span className="ml-1 rounded bg-warning/15 px-1.5 text-warning">not counted: {x.void_reason}</span> : null}
        {x.version !== "current" ? (
          <span className="ml-1 rounded bg-foreground/10 px-1.5">{x.version === "earlier" ? "earlier version of this task" : "earlier task set"}</span>
        ) : null}
      </summary>
      <div className="mt-2 flex flex-col gap-2">
        <div className="text-[12px]">
          Final answer: <code className="font-mono">{x.answer ?? "(none)"}</code> · stop: {x.stop ?? "–"} · run {x.run}
        </div>
        {x.question_seen ? (
          <div className="rounded-md bg-foreground/[0.05] px-2 py-1.5 text-[12px]">
            Question this trial saw: {x.question_seen}
            <br />
            Key at the time: <code className="font-mono">{fmt(x.key_seen)}</code>
          </div>
        ) : null}
        {x.system_prompt !== currentPrompt ? (
          <details className="text-[12px]">
            <summary className="cursor-pointer text-muted">This trial saw an earlier system prompt</summary>
            <pre className="mt-1 whitespace-pre-wrap font-mono text-[11.5px]">{prompts?.[x.system_prompt] ?? ""}</pre>
          </details>
        ) : null}
        <ol className="flex flex-col gap-1.5">
          {x.steps.map((s, k) =>
            s.kind === "assistant" ? (
              <li key={k} className="border-l-2 border-border pl-2.5">
                <div className="text-[11px] font-medium text-muted">model</div>
                {s.reasoning ? (
                  <details>
                    <summary className="cursor-pointer text-[11.5px] text-muted">reasoning ({n(s.reasoning.length)} chars)</summary>
                    <pre className="whitespace-pre-wrap font-mono text-[11px] text-muted">{s.reasoning}</pre>
                  </details>
                ) : null}
                {s.text ? <p className="whitespace-pre-wrap">{s.text}</p> : null}
                {s.calls.map((c, j) => (
                  <pre key={j} className="mt-1 overflow-x-auto rounded-md bg-code px-2 py-1.5 font-mono text-[11.5px]">
                    <span className="text-muted">$ {c.name}</span>
                    {"\n"}
                    {c.input}
                  </pre>
                ))}
              </li>
            ) : (
              <li key={k} className="border-l-2 border-border pl-2.5">
                <div className="text-[11px] font-medium text-muted">tool output</div>
                <pre className="max-h-72 overflow-auto rounded-md bg-code px-2 py-1.5 font-mono text-[11.5px]">{s.text || "(empty)"}</pre>
              </li>
            ),
          )}
        </ol>
      </div>
    </details>
  );
}
