export type Phase = { n: number; title: string; state: "done" | "active" | "todo" };
export type Flow = { title: string; text: string };
export type Family = {
  code: string;
  name: string;
  template: string;
  level: string;
  pred_frontier: string;
  pred_qwen: string;
  train: number;
  dev: number;
  test: number;
  majority: number;
};
export type Sample = { id: string; site: number; q: string; a: string };
export type Step = { kind: "call" | "out" | "say"; text: string };
export type Episode = {
  id: string;
  family: string;
  question: string;
  key: unknown;
  reward: number | null;
  turns: number;
  tokens: number;
  steps: Step[];
};

/** Phase 4: one model's results on one family. `hist[k]` = tasks solved k times out of `tries`. */
export type ScreenCell = {
  tasks: number;
  tries: number;
  pass_rate: number;
  in_band: number;
  zero: number;
  always: number;
  hist: number[];
};
export type ScreenModel = {
  id: string;
  label: string;
  tasks: number;
  tries: number;
  cost_usd: number;
  overall: ScreenCell;
  by_family: Record<string, ScreenCell | null>;
};
/** `pred` maps a model id to the Phase 2 predicted range, e.g. { haiku: "80–95%" }. */
export type ScreenFamily = { code: string; name: string; pred?: Record<string, string> };
export type ScreenRound = {
  id: string;
  title: string;
  notes?: string[];
  families: ScreenFamily[];
  models: ScreenModel[];
};
export type Screen = { generated: string; rounds: ScreenRound[]; notes: string[] };

export type IfcFamily = { code: string; question: string; answer: string; traps: string; tasks: number; split: string };
export type VarianceCell = {
  tasks: number;
  mean: number;
  buckets: Record<string, number>;
  in_band: number;
  grpo_variance: number;
};
/** Phase 4c: one model's per-task solve-rate spread over the IFC train + dev pool. */
export type VarianceModel = {
  id: string;
  label: string;
  role: "frontier" | "trainee";
  tries_per_task: Record<string, number>;
  overall: VarianceCell;
  by_tier: Record<string, VarianceCell>;
};
export type IfcWorld = { stats: [string, string][]; families: IfcFamily[]; checks: [string, string, string][] };

export type Dashboard = {
  stats: [string, string][];
  split: Record<string, number>;
  checks: [string, string, string][];
  families: Family[];
  samples: Record<string, Sample[]>;
  episodes: Episode[];
  model: string;
  phases: Phase[];
  flow: Flow[];
  screen: Screen | null;
  ifc?: IfcWorld;
  variance?: VarianceModel[];
};
