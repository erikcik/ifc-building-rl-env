/** Task explorer data, written by scripts/dashboard/explorer.py into public/explorer/. */

export type ExplorerTotals = {
  tasks: number;
  tasks_by_world: Record<string, number>;
  tasks_by_split: Record<string, Record<string, number>>;
  tasks_with_trials: number;
  trials: number;
  successes: number;
  valid_trials: number;
  valid_successes: number;
  by_model: Record<string, { trials: number; successes: number }>;
  runs: number;
};

export type ExplorerRun = {
  id: string;
  label: string;
  round: string;
  model: string;
  world: "ifc" | "swiss";
  max_turns: number | null;
  trials: number;
  successes: number;
  valid_trials: number;
  valid_successes: number;
  started: number | null;
  void: string[];
};

export type TaskRow = {
  id: string;
  file: string;
  world: "ifc" | "swiss";
  split: string;
  variant: string;
  family: string;
  place: string;
  question: string;
  answer_type: string;
  key: string;
  traps: number;
  trials: number;
  valid_trials: number;
  successes: number;
  by_model: Record<string, [number, number]>;
};

export type ExplorerIndex = {
  totals: ExplorerTotals;
  runs: ExplorerRun[];
  families: Record<string, string>;
  tasks: TaskRow[];
};

export type Step =
  | { kind: "assistant"; text: string; reasoning: string; calls: { name: string; input: string }[] }
  | { kind: "tool"; text: string };

export type Trial = {
  run: string;
  run_label: string;
  model: string;
  max_turns: number | null;
  reward: number;
  valid: boolean;
  void_reason: string | null;
  version: "current" | "earlier" | "archived";
  question_seen: string | null;
  key_seen: unknown;
  system_prompt: string;
  answer: string | null;
  stop: string | null;
  turns: number;
  tokens_in: number | null;
  tokens_out: number | null;
  seconds: number | null;
  steps: Step[];
};

export type TaskDetail = {
  task: {
    id: string;
    world: "ifc" | "swiss";
    split: string;
    variant: string;
    place: string;
    family: string;
    question: string;
    answer_type: string;
    key: unknown;
    meta: Record<string, unknown> & { traps?: string[]; shortcuts?: Record<string, unknown> };
    system_prompt: string;
  };
  family_name: string;
  trials: Trial[];
};
