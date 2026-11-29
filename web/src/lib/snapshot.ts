/**
 * The Training page's data, read at build time from the committed snapshots of the two RunPod pods' logs
 * (web/src/data/pod_a_snapshot.json and pod_b_snapshot.json, written by scripts/dashboard/snapshot.py).
 * Both pods are deleted; nothing here fetches at request time, so the site exports as static files.
 */
import snapA from "@/data/pod_a_snapshot.json";
import snapB from "@/data/pod_b_snapshot.json";

const A = snapA as Record<string, string>;
const B = snapB as Record<string, string>;

export const PLAN = {
  gpu: "2x H200 (RunPod, $5.29/h each): pod A trained and ran the final test, pod B tested checkpoints",
  note:
    "Training ran 13:22-17:21 UTC on 29 Nov 2026 and stopped at the time limit after 7 updates (4 batches of " +
    "episodes) to keep the budget for the final test. The final adapter was merged into the model and tested on the " +
    "held-out buildings.",
};

/** Base model on the 77 trained-family test tasks (baseline run 9b1fb27f): the curve's starting point. */
export const BASE_TRAINED = { solved: 23, tries: 154 };

export type StageState = "waiting" | "running" | "done" | "failed" | "stopped";

const STAGES: { key: string; title: string; total?: number; what: string; log?: string; pod?: "A" | "B"; state?: StageState }[] = [
  { key: "baseline_test", title: "Baseline test", total: 286, log: "logs/eval_baseline_test.log", pod: "A",
    what: "the base model on the 143 held-out test tasks, 2 tries each, before any training" },
  { key: "train", title: "GRPO training",
    what: "4 tasks from the 9 families that fail most x 8 tries per batch, 2 updates per batch, learning rate 2e-5, stopped at the time limit after 7 updates" },
  { key: "ckpt2", title: "Test after 2 updates", total: 77, log: "logs/eval_ckpt2.log", pod: "B",
    what: "pod B: the checkpoint on the 77 trained-family test tasks, 1 try each" },
  { key: "ckpt4", title: "Test after 4 updates", total: 77, log: "logs/eval_ckpt4.log", pod: "B", state: "stopped",
    what: "pod B: the same 77 tasks, 1 try each. Stopped at 76 of 77 after one episode ran a command for 50 minutes; 4 updates is the checkpoint before the last three" },
  { key: "final_test", title: "Final test, trained families (pod A share)", total: 44, log: "logs/eval_final_test.log", pod: "A",
    what: "the trained model on 22 of the 77 trained-family test tasks, 2 tries each" },
  { key: "final_b", title: "Final test, trained families (pod B share)", total: 110, log: "logs/eval_final_b.log", pod: "B",
    what: "the other 55 tasks, 2 tries each, run in parallel on the second pod" },
  { key: "final_rest", title: "Final test, other families", total: 66, log: "logs/eval_final_rest.log", pod: "A",
    what: "the other 66 test tasks, 1 try each: checks that nothing got worse" },
];

const ROLL = /^(\d\d:\d\d:\d\d)\s+INFO rollout done: .*reward=([\d.]+) turns=(\d+) stop=(\w+)/;
// Warnings (and torch's W1129-style log lines) are noise; so are the indented source lines Python prints under them.
const NOISE = /warn|deprecat|^W\d{4} |^\s*$/i;
const PROGRESS = /\d+%\|| \d+\/\d+ \[|Completed \|/;

export type Progress = {
  done: number; solved: number; mean_turns: number | null; stops: Record<string, number>;
  started: string | null; last: string | null; summary: string | null;
};

function evalProgress(text: string | undefined): Progress | null {
  if (text === undefined) return null;
  let done = 0, solved = 0, turns = 0;
  const stops: Record<string, number> = {};
  let first: string | null = null, last: string | null = null, summary: string | null = null;
  for (const line of text.split("\n")) {
    const m = ROLL.exec(line);
    if (m) {
      done += 1;
      solved += Number(m[2]) === 1 ? 1 : 0;
      turns += Number(m[3]);
      stops[m[4]] = (stops[m[4]] ?? 0) + 1;
      last = m[1];
    } else if (first === null && /^\d\d:\d\d:\d\d/.test(line)) {
      first = line.slice(0, 8);
    }
    if (line.includes("episodes ok")) summary = line.trim().replace(/: \/opt\/rl_out\/runs\//, ": ");
  }
  return { done, solved, mean_turns: done ? turns / done : null, stops, started: first, last, summary };
}

function tail(text: string | undefined, n = 4): string[] | null {
  if (text === undefined) return null;
  const clean = text.replace(/\x1b\[[0-9;]*m/g, "");
  // A progress bar redraws itself with \r: keep only its latest state, and only the latest progress bar overall.
  const raw = clean.split("\n").map((l) => l.split("\r").filter((seg) => seg.trim()).pop() ?? "");
  const lines = raw.filter((l) => !/^\s/.test(l) || PROGRESS.test(l)).map((l) => l.trim()); // tqdm indents bars < 100%
  const kept = lines.filter((l) => l && !NOISE.test(l));
  const lastBar = kept.findLastIndex((l) => PROGRESS.test(l));
  return kept.filter((l, i) => !PROGRESS.test(l) || i === lastBar).slice(-n).map((l) => l.slice(0, 240));
}

function trainStatus(): Record<string, unknown> | null {
  try {
    return JSON.parse(A["training/status.json"]);
  } catch {
    return null;
  }
}

export function metricsSnapshot() {
  const train: Record<string, number | string>[] = [], evals: Record<string, number | string>[] = [];
  for (const line of (A["training/metrics.jsonl"] ?? "").split("\n")) {
    if (!line.trim()) continue;
    const row = JSON.parse(line);
    (row.kind === "eval" ? evals : train).push(row);
  }
  return { ...(trainStatus() ?? { status: "unknown" }), train, eval: evals } as {
    status: string; config?: Record<string, unknown>; step?: number; started?: number; ended?: number; updated?: number;
    train: Record<string, number | string>[]; eval: Record<string, number | string>[];
  };
}

export function pipelineSnapshot() {
  const status = trainStatus();
  const progressOf: Record<string, Progress | null> = {};
  const stages = STAGES.map((s) => {
    if (s.key === "train") {
      const st = status?.status;
      const state: StageState = st === "failed" ? "failed" : st === "finished" ? "done" : "stopped";
      return { ...s, state, status, log: tail(A["logs/train.log"]), progress: null };
    }
    const progress = s.log ? evalProgress((s.pod === "B" ? B : A)[s.log]) : null;
    progressOf[s.key] = progress;
    const state: StageState = s.state ?? (progress?.summary ? "done" : "stopped");
    return { ...s, state, progress, status: null, log: null };
  });
  // Test solve rate on the 77 trained-family test tasks as training went on (descriptive; not used to pick a model).
  // The end point pools every trained try in the results table: the update-4 checkpoint and both pods' final shares.
  const ck2 = progressOf.ckpt2, ck4 = progressOf.ckpt4, fin = progressOf.final_test, finb = progressOf.final_b;
  const curve = [
    { label: "base", solved: BASE_TRAINED.solved, tries: BASE_TRAINED.tries },
    ...(ck2 ? [{ label: "after 2 updates", solved: ck2.solved, tries: ck2.done }] : []),
    ...(ck4 && fin && finb
      ? [{ label: "after 7 updates", solved: ck4.solved + fin.solved + finb.solved, tries: ck4.done + fin.done + finb.done }]
      : []),
  ];
  return { stages, curve, chain: tail(A["logs/final_eval.log"], 3), plan: PLAN };
}

export type Pipeline = ReturnType<typeof pipelineSnapshot>;
export type Metrics = ReturnType<typeof metricsSnapshot>;
