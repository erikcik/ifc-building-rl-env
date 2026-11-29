"""Build the dashboard's task explorer: every task created, and every trial any model ran on it.

usage: explorer.py [out_dir]   (default web/public/explorer; gitignored, rebuilt from the repo + data/runs)

Writes
  index.json            totals, runs, family names, and one row per task (for the list view)
  prompts.json          system prompts, deduplicated by hash (a trial points at the one it actually saw)
  tasks/<id>.json       one task: its full definition and every trial with the step-by-step trajectory

A trial is matched to the current task by id; if the question or key it saw differs from today's task, it is shown as
an earlier version (with the question it actually saw). Runs listed in RUNS can void some of their trials (an earlier,
ambiguous wording) - those stay visible but are not counted as valid.
"""
import collections, glob, hashlib, json, os, re, shutil, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "web", "public", "explorer")
sys.path.insert(0, os.path.join(ROOT, "environments", "ifc_buildings"))
sys.path.insert(0, os.path.join(ROOT, "environments", "swiss_dwellings"))
from ifc_buildings.grading import extract_answer  # noqa: E402
from ifc_buildings.prompts import SYSTEM_PROMPT as IFC_PROMPT  # noqa: E402
from swiss_dwellings.prompts import SYSTEM_PROMPT as SWISS_PROMPT, SYSTEM_PROMPT_V2 as SWISS_PROMPT_V2  # noqa: E402

CAP_TOOL, CAP_REASON, CAP_TEXT = 3000, 4000, 6000

FAMILIES = {
    "F1": "Area total", "F2": "Count apartments", "F3": "Windowless rooms", "F4": "Door path", "F5": "Compliance list",
    "F6": "Biggest floor", "F7": "Daylight rule", "F8": "Through-rooms", "F9": "Site ranking",
    "IF1": "Doors on a storey", "IF2": "Narrow doors (count)", "IF3": "Space net area", "IF4": "Door's two spaces",
    "IF5": "Storey net area", "IF6": "Windows of a space", "IF7": "Door opening area", "IF8": "External wall area",
    "IF9": "Space with most doors", "IF10": "Low-daylight spaces", "IF11": "Narrow doors (list)",
    "IF12": "Doors in external walls", "IF13": "Window-to-wall ratio", "IF14": "Geometric space area",
    "IF15": "Geometric storey area", "IF16": "Storey summary", "IF17": "Building summary", "IF18": "Facade sheet",
}

# What each run was, and which of its trials no longer count. Keys are the run directory's 8-character suffix.
RUNS = {
    "40faece2": ("Smoke test, free Gemma 4", "Phase 3 smoke", {"all": "rate-limited (HTTP 429): no real attempt"}),
    "647b868f": ("Smoke test, free Nemotron 3 Ultra", "Phase 3 smoke", {}),
    "c6925eb6": ("Calibration, Swiss v1", "Phase 4 Swiss", {}),
    "cce084a9": ("Screen, Swiss v1 (F1-F6), 8 tries", "Phase 4 Swiss", {}),
    "b40f23c1": ("Calibration, Swiss v1", "Phase 4 Swiss", {}),
    "bf94c777": ("Screen, Swiss v1 (F1-F6), 8 tries", "Phase 4 Swiss", {}),
    "c1aaa608": ("Screen, Swiss v2 prototypes (F7-F9)", "Phase 4 Swiss", {}),
    "60e8b0e4": ("Screen, Swiss v2 prototypes (F7-F9)", "Phase 4 Swiss", {}),
    "f80c2243": ("Calibration, IFC v1", "Phase 4b IFC", {}),
    "85f28173": ("Screen, IFC v1 (IF1-IF6), 12 turns", "Phase 4b IFC", {}),
    "8c771cfc": ("Screen, IFC v1 (IF1-IF6), 12 turns", "Phase 4b IFC", {}),
    "bb2dd126": ("Turn-budget control, IFC v1, 30 turns", "Phase 4b IFC", {}),
    "44c2f573": ("Smoke test, IFC v2 families", "Phase 4c IFC", {}),
    "9f7e2b3d": ("Screen, IF1-IF11", "Phase 4c IFC", {}),
    "502c3416": ("Screen, IF12-IF16", "Phase 4c IFC",
                 {"IF16": "earlier wording: 'those doors' was ambiguous; re-screened in 6905f588"}),
    "67d6e55e": ("Screen, all families, 20 turns", "Phase 4c IFC",
                 {"IF16": "earlier wording: 'those doors' was ambiguous"}),
    "43ff4293": ("Screen, IF17 building summaries", "Phase 4c IFC",
                 {"IF17": "earlier wording: 'those doors' was ambiguous; re-screened in 6905f588"}),
    "6905f588": ("Re-screen, IF16/IF17 with fixed wording", "Phase 4c IFC",
                 {"IF17-city_house_munich-22": "file holds 3 buildings; task now names one (re-run in 28a1bde9)"}),
    "28a1bde9": ("Re-run, city-house building summary", "Phase 4c IFC", {}),
    "27c4006b": ("Frontier check, Haiku's hardest (1)", "Phase 4c IFC", {}),
    "6a816be5": ("Frontier check, Haiku's hardest (2)", "Phase 4c IFC", {}),
    "6bb1f7d9": ("Screen, IF18 facade sheets", "Phase 4c IFC", {}),
    "8f0d4735": ("Screen, IF18 facade sheets", "Phase 4c IFC", {}),
    "e57d3018": ("Frontier confirmation, 4 more tries", "Phase 4c IFC", {}),
    "9e05a18b": ("Smoke test on the pod (failed setup)", "Phase 5 Qwen3.8-27B",
                 {"all": "setup error: the task class demanded a container runtime; no episode ran"}),
    "ac55a5c9": ("Smoke test on the pod (failed setup)", "Phase 5 Qwen3.8-27B",
                 {"all": "setup error: the harness could not install its chat program under proot; no episode ran"}),
    "0507f0d5": ("Smoke test on the pod, 3 dev tasks", "Phase 5 Qwen3.8-27B", {}),
    "9b1fb27f": ("Baseline before training, held-out test, 2 tries", "Phase 5 Qwen3.8-27B", {}),
    "37dcf41f": ("Smoke test on the second pod, 1 dev task", "Phase 5 Qwen3.8-27B", {}),
    "66c10527": ("Checkpoint after 2 updates, trained-family test tasks, 1 try", "Phase 5 Qwen3.8-27B", {}),
    "7754f8b9": ("Checkpoint after 4 updates, 76 of 77 trained-family test tasks, 1 try", "Phase 5 Qwen3.8-27B", {}),
    "4052af84": ("Final test, other-family test tasks, 1 try", "Phase 5 Qwen3.8-27B", {}),
    "8612c81b": ("Final test, trained-family test tasks, 2 tries", "Phase 5 Qwen3.8-27B", {}),
    "3f10f9c1": ("Final test, trained-family test tasks, 2 tries, second pod", "Phase 5 Qwen3.8-27B", {}),
    "a1e58f7d": ("Validation: the reference solver in the sandbox", "Phase 3 validation", {}),
}

MODEL_LABEL = {"anthropic--claude-haiku-5.5": "Claude Haiku 5.5", "anthropic--claude-sonnet-5.5": "Claude Sonnet 5.5",
               "qwen--qwen3.8-27b": "Qwen3.8-27B", "google--gemma-4-31b-it:free": "Gemma 4 31B (free)",
               "nvidia--nemotron-3-ultra-550b-a55b:free": "Nemotron 3 Ultra (free)",
               "Qwen--Qwen3.8-27B": "Qwen3.8-27B", "qwen--qwen3.8-27b-lora": "Qwen3.8-27B + LoRA",
               "qwen3.8-27b-grpo-step4": "Qwen3.8-27B after 4 GRPO updates (checkpoint)",
               "qwen3.8-27b-grpo": "Qwen3.8-27B after GRPO (final)",
               "qwen3.8-27b-grpo-step2": "Qwen3.8-27B after 2 GRPO updates",
               "qwen3.8-27b-grpo-step4": "Qwen3.8-27B after 4 GRPO updates"}


def default_label(rd, cfg_text):
    """Runs not listed in RUNS (e.g. runs on the training pod): describe them from their own config."""
    split = re.search(r'split\s*=\s*"([^"]+)"', cfg_text or "")
    think = "thinking off" if "enable_thinking = false" in (cfg_text or "") else "thinking on"
    where = "RunPod, vLLM" if "127.0.0.1" in (cfg_text or "") else "OpenRouter"
    return (f"Run on {split.group(1) if split else '?'} ({where}, {think})", "Phase 5 Qwen3.8-27B")


def cap(s, n):
    s = s or ""
    return s if len(s) <= n else s[: int(n * 0.7)] + f"\n… [{len(s) - n:,} characters cut] …\n" + s[-int(n * 0.3):]


def safe(tid):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", tid)


def phash(text):
    return hashlib.sha1((text or "").encode()).hexdigest()[:10]


def load_tasks():
    tasks = {}
    for split in ("train", "dev", "test"):
        for line in open(os.path.join(ROOT, "environments", "ifc_buildings", "ifc_buildings", "tasks", f"{split}.jsonl")):
            t = json.loads(line)
            tasks[("ifc", t["id"])] = {"world": "ifc", "split": split, "variant": "", "place": t["project"],
                                       "system_prompt": phash(IFC_PROMPT), **t}
        for line in open(os.path.join(ROOT, "environments", "swiss_dwellings", "swiss_dwellings", "tasks", f"{split}.jsonl")):
            t = json.loads(line)
            tasks[("swiss", t["id"])] = {"world": "swiss", "split": split, "variant": "v1", "place": f"site {t['site_id']}",
                                         "system_prompt": phash(SWISS_PROMPT), **t}
    for line in open(os.path.join(ROOT, "environments", "swiss_dwellings", "swiss_dwellings", "tasks_v2", "dev.jsonl")):
        t = json.loads(line)
        tasks[("swiss", t["id"])] = {"world": "swiss", "split": "dev", "variant": "v2", "place": f"site {t['site_id']}",
                                     "system_prompt": phash(SWISS_PROMPT_V2), **t}
    return tasks


def steps_of(trace):
    out = []
    for node in trace.get("nodes", []):
        m = node.get("message") or {}
        role = m.get("role")
        if role == "assistant":
            calls = []
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or tc
                args = fn.get("arguments")
                try:
                    a = json.loads(args) if isinstance(args, str) else (args or {})
                except json.JSONDecodeError:
                    a = {"raw": args}
                calls.append({"name": fn.get("name") or tc.get("name"),
                              "input": cap(a.get("command") if isinstance(a, dict) and "command" in a else json.dumps(a), CAP_TEXT)})
            out.append({"kind": "assistant", "text": cap(str(m.get("content") or ""), CAP_TEXT),
                        "reasoning": cap(str(m.get("reasoning_content") or m.get("reasoning") or ""), CAP_REASON), "calls": calls})
        elif role == "tool":
            out.append({"kind": "tool", "text": cap(str(m.get("content") or ""), CAP_TOOL)})
    return out


def main():
    tasks = load_tasks()
    prompts = {phash(p): p for p in (IFC_PROMPT, SWISS_PROMPT, SWISS_PROMPT_V2)}
    trials = collections.defaultdict(list)
    archived = {}
    runs = []
    for rd in sorted(glob.glob(os.path.join(ROOT, "data", "runs", "*")), key=os.path.getmtime):
        name = os.path.basename(rd)
        world = "ifc" if name.startswith("ifc-buildings") else "swiss"
        suffix = name[-8:]
        model_key = name.split("--", 1)[1].rsplit("--bash", 1)[0]
        model = MODEL_LABEL.get(model_key, model_key)
        cfg = os.path.join(rd, "configs", "run.toml")
        cfg_text = open(cfg).read() if os.path.exists(cfg) else ""
        mt = re.search(r"max_turns\s*=\s*(\d+)", cfg_text)
        label, rnd, void = RUNS.get(suffix, (*default_label(rd, cfg_text), {}))
        if not os.path.exists(os.path.join(rd, "traces.jsonl")):
            continue
        n = ok = n_valid = ok_valid = 0
        start = None
        for line in open(os.path.join(rd, "traces.jsonl")):
            ep = json.loads(line)
            if not ep.get("traces"):
                continue                               # an episode that failed before its first try
            d = ep["task"]["data"]
            tr = ep["traces"][-1]
            c = (tr.get("rewards") or {}).get("correct")
            c = c.get("score") if isinstance(c, dict) else c
            reward = float(c or 0.0)
            tid = d["id"]
            fam = d["family"].split("_")[0]
            reason = void.get("all") or void.get(tid) or void.get(fam)
            cur = tasks.get((world, tid))
            question = d.get("prompt") or ""
            if cur is None:
                version = "archived"
                archived.setdefault((world, tid), {"world": world, "split": "-", "variant": "earlier task set",
                                                   "place": d.get("project") or f"site {d.get('site_id', '?')}",
                                                   "id": tid, "family": d["family"], "question": question,
                                                   "answer_type": d.get("answer_type"), "key": d.get("key"),
                                                   "meta": d.get("meta") or {}, "system_prompt": phash(d.get("system_prompt"))})
            else:
                version = "current" if (question.strip() == cur["question"].strip() and d.get("key") == cur["key"]) else "earlier"
            prompts.setdefault(phash(d.get("system_prompt")), d.get("system_prompt") or "")
            timing = tr.get("timing") or {}
            agent = timing.get("agent") or {}
            t0 = timing.get("start")
            start = min(start, t0) if (start and t0) else (t0 or start)
            msgs = [x["message"] for x in tr.get("nodes", []) if (x.get("message") or {}).get("role") == "assistant"]
            final = str(msgs[-1].get("content") or "") if msgs else ""
            trial = {"run": suffix, "run_label": label, "model": model, "max_turns": int(mt.group(1)) if mt else None,
                     "reward": reward, "valid": reason is None, "void_reason": reason, "version": version,
                     "question_seen": question if version != "current" else None,
                     "key_seen": d.get("key") if version != "current" else None,
                     "system_prompt": phash(d.get("system_prompt")), "answer": extract_answer(final),
                     "stop": tr.get("stop_condition"), "turns": len(tr.get("calls") or []),
                     "tokens_in": ep.get("num_input_tokens"), "tokens_out": ep.get("num_output_tokens"),
                     "seconds": round((agent.get("end") or 0) - (agent.get("start") or 0), 1) if agent.get("start") else None,
                     "steps": steps_of(tr)}
            trials[(world, tid)].append(trial)
            n += 1
            ok += reward == 1.0
            if reason is None:
                n_valid += 1
                ok_valid += reward == 1.0
        runs.append({"id": suffix, "label": label, "round": rnd, "model": model, "world": world,
                     "max_turns": int(mt.group(1)) if mt else None, "trials": n, "successes": ok,
                     "valid_trials": n_valid, "valid_successes": ok_valid, "started": start,
                     "void": [f"{k}: {v}" for k, v in void.items()]})
    tasks.update(archived)

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "tasks"))
    rows = []
    natural = lambda text: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", text)]
    for (world, tid), t in sorted(tasks.items(), key=lambda x: (x[0][0], natural(x[1]["family"].split("_")[0]),
                                                                natural(x[0][1]))):
        tr = trials.get((world, tid), [])
        valid = [x for x in tr if x["valid"] and x["version"] == "current"]
        by_model = collections.defaultdict(lambda: [0, 0])
        for x in valid:
            by_model[x["model"]][0] += 1
            by_model[x["model"]][1] += x["reward"] == 1.0
        fam = t["family"].split("_")[0]
        key = t["key"]
        key_preview = (f"{len(key)} ids" if isinstance(key, list) and len(key) > 2 else
                       "; ".join(f"{k}={v[1]}" for k, v in key.items()) if isinstance(key, dict) else json.dumps(key))
        rows.append({"id": tid, "file": f"{world}--{safe(tid)}", "world": world, "split": t["split"],
                     "variant": t["variant"], "family": fam, "place": t["place"], "question": t["question"][:220],
                     "answer_type": t["answer_type"], "key": key_preview[:120],
                     "traps": len((t.get("meta") or {}).get("traps") or []),
                     "trials": len(tr), "valid_trials": len(valid),
                     "successes": sum(1 for x in valid if x["reward"] == 1.0),
                     "by_model": {m: v for m, v in by_model.items()}})
        detail = {"task": {k: v for k, v in t.items()}, "family_name": FAMILIES.get(fam, fam), "trials": tr}
        with open(os.path.join(OUT, "tasks", f"{world}--{safe(tid)}.json"), "w") as fh:
            json.dump(detail, fh, separators=(",", ":"))
    all_trials = [x for v in trials.values() for x in v]
    totals = {
        "tasks": len(rows),
        "tasks_by_world": dict(collections.Counter(r["world"] for r in rows)),
        "tasks_by_split": {w: dict(collections.Counter(r["split"] for r in rows if r["world"] == w)) for w in ("ifc", "swiss")},
        "tasks_with_trials": sum(1 for r in rows if r["trials"]),
        "trials": len(all_trials), "successes": sum(1 for x in all_trials if x["reward"] == 1.0),
        "valid_trials": sum(1 for x in all_trials if x["valid"]),
        "valid_successes": sum(1 for x in all_trials if x["valid"] and x["reward"] == 1.0),
        "by_model": {m: {"trials": sum(1 for x in all_trials if x["model"] == m and x["valid"]),
                         "successes": sum(1 for x in all_trials if x["model"] == m and x["valid"] and x["reward"] == 1.0)}
                     for m in sorted({x["model"] for x in all_trials})},
        "runs": len(runs),
    }
    json.dump({"totals": totals, "runs": runs, "families": FAMILIES, "tasks": rows},
              open(os.path.join(OUT, "index.json"), "w"), separators=(",", ":"))
    json.dump(prompts, open(os.path.join(OUT, "prompts.json"), "w"))
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(OUT) for f in fs)
    print(f"{totals['tasks']:,} tasks ({totals['tasks_by_world']}), {totals['trials']:,} trials "
          f"({totals['valid_trials']:,} valid, {totals['valid_successes']:,} solved), {len(runs)} runs, "
          f"{len(prompts)} system prompts, archived tasks {len(archived)}, output {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
