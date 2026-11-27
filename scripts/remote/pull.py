"""Mirror the training pod's output folder into the repo, so the dashboard shows it while it runs.

usage: python scripts/remote/pull.py <PULL_URL> [--every 30] [--once]
  PULL_URL is the pod's read-only file server (remote/serve_out.py) behind RunPod's HTTPS proxy:
  https://<pod-id>-8800.proxy.runpod.net/<token>/

Copies
  runs/<run>/...            -> data/runs/<run>/...          (vf-run traces; the explorer is rebuilt when they change)
  training/metrics.jsonl    -> web/public/training/metrics.json (parsed for the Training page)
  logs/*                    -> data/remote/logs/*             (for debugging)
Append-only files are fetched incrementally with a Range request.
"""
import json, os, re, subprocess, sys, time, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
URL = sys.argv[1].rstrip("/") + "/"
EVERY = int(sys.argv[sys.argv.index("--every") + 1]) if "--every" in sys.argv else 30
ONCE = "--once" in sys.argv
# --tag NAME: a second pod. Its runs still go to data/runs/; its other files to data/remote_NAME/, with its own state,
# and it writes nothing under web/public/ (the dashboard reads that pod directly).
TAG = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else ""
LOCAL = os.path.join(ROOT, "data", f"remote_{TAG}" if TAG else "remote")
STATE = os.path.join(LOCAL, "pull_state.json")


def get(path, start=0):
    headers = {"User-Agent": "rl-showcase-puller/1.0"}       # the proxy refuses Python's default user agent
    if start:
        headers["Range"] = f"bytes={start}-"
    req = urllib.request.Request(URL + path, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def target(rel):
    if rel.startswith("runs/"):
        return os.path.join(ROOT, "data", "runs", rel[len("runs/"):])
    return os.path.join(LOCAL, rel)


def training_json():
    """training/metrics.jsonl (one JSON object per log line from the trainer) -> web/public/training/metrics.json"""
    src = os.path.join(ROOT, "data", "remote", "training", "metrics.jsonl")
    status_f = os.path.join(ROOT, "data", "remote", "training", "status.json")
    if not os.path.exists(src):
        return
    train, evals = [], []
    for line in open(src):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue                                  # a line still being written
        (evals if row.get("kind") == "eval" else train).append(row)
    try:
        status = json.load(open(status_f))
    except (OSError, json.JSONDecodeError):
        status = {"status": "running"}               # missing, or caught mid-rewrite
    out = os.path.join(ROOT, "web", "public", "training")
    os.makedirs(out, exist_ok=True)
    tmp = os.path.join(out, "metrics.json.tmp")
    json.dump({**status, "train": train, "eval": evals, "pulled": time.time()}, open(tmp, "w"))
    os.replace(tmp, os.path.join(out, "metrics.json"))


# The pod's work in order. Each evaluation is a vf-run whose log is logs/eval_<label>.log; training is train.log.
STAGES = [
    {"key": "baseline_test", "title": "Baseline test", "total": 286,
     "what": "the base model on the 143 held-out test tasks, 2 tries each, before any training"},
    {"key": "train", "title": "GRPO training",
     "what": "4 train tasks x 8 tries per step; 16 dev tasks x 2 tries every 3 steps"},
    {"key": "final_test", "title": "Final test", "total": 143,
     "what": "the trained adapter on the same 143 test tasks, 1 try each"},
]
ROLL = re.compile(r"^(\d\d:\d\d:\d\d)\s+INFO rollout done: .*reward=([\d.]+) turns=(\d+) stop=(\w+)")
NOISE = re.compile(r"warn|deprecat|^\s*$|it/s\]|s/it\]", re.I)


def eval_progress(label):
    path = os.path.join(ROOT, "data", "remote", "logs", f"eval_{label}.log")
    if not os.path.exists(path):
        return None
    done = solved = turns = 0
    stops, first, last, summary = {}, None, None, None
    for line in open(path, errors="replace"):
        m = ROLL.match(line)
        if m:
            done += 1
            solved += float(m.group(2)) == 1.0
            turns += int(m.group(3))
            stops[m.group(4)] = stops.get(m.group(4), 0) + 1
            last = m.group(1)
        elif first is None and re.match(r"^\d\d:\d\d:\d\d", line):
            first = line[:8]
        if "episodes ok" in line:
            summary = line.strip()
    return {"done": done, "solved": solved, "mean_turns": turns / done if done else None, "stops": stops,
            "started": first, "last": last, "summary": summary}


def log_tail(name, n=4):
    """The last few meaningful lines of a pod log (progress bars and warnings dropped)."""
    path = os.path.join(ROOT, "data", "remote", "logs", name)
    if not os.path.exists(path):
        return None
    text = re.sub(r"\x1b\[[0-9;]*m", "", open(path, errors="replace").read()[-20000:])
    lines = [seg.strip() for line in text.split("\n") for seg in line.split("\r")[-1:]]
    return [l[:240] for l in lines if l and not NOISE.search(l)][-n:]


def pipeline_json():
    """What the pod is doing now, for the Training page: each stage's progress, and the trainer's latest log lines."""
    status_f = os.path.join(ROOT, "data", "remote", "training", "status.json")
    try:
        train_status = json.load(open(status_f))
    except (OSError, json.JSONDecodeError):
        train_status = None                           # missing, or caught mid-rewrite
    plan_f = os.path.join(ROOT, "data", "remote", "plan.json")
    stages = []
    for s in STAGES:
        st = dict(s)
        if s["key"] == "train":
            tail = log_tail("train.log")
            st["state"] = ("done" if train_status and train_status.get("status") in ("finished", "failed") else
                           "running" if tail is not None else "waiting")
            if train_status and train_status.get("status") == "failed":
                st["state"] = "failed"
            st["status"] = train_status
            st["log"] = tail
        else:
            p = eval_progress(s["key"])
            st["progress"] = p
            st["state"] = "waiting" if p is None else "done" if p["summary"] else "running"
        stages.append(st)
    out = os.path.join(ROOT, "web", "public", "training")
    os.makedirs(out, exist_ok=True)
    tmp = os.path.join(out, "pipeline.json.tmp")
    json.dump({"stages": stages, "chain": log_tail("chain.log", 3),
               "plan": json.load(open(plan_f)) if os.path.exists(plan_f) else None, "pulled": time.time()},
              open(tmp, "w"))
    os.replace(tmp, os.path.join(out, "pipeline.json"))


def main():
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    while True:
        try:
            files = json.loads(get("index.json"))["files"]
            changed_runs = False
            for f in files:
                rel, size = f["path"], f["size"]
                have = state.get(rel, 0)
                if size == have:
                    continue
                dst = target(rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                # Append-only logs grow at the end: fetch only the new tail. JSON files are rewritten: fetch whole.
                if size > have and os.path.exists(dst) and os.path.getsize(dst) == have and not rel.endswith(".json"):
                    with open(dst, "ab") as fh:              # append the new tail
                        fh.write(get(rel, have))
                else:
                    with open(dst, "wb") as fh:
                        fh.write(get(rel))
                state[rel] = size
                changed_runs |= rel.startswith("runs/") and rel.endswith("traces.jsonl")
            os.makedirs(os.path.dirname(STATE), exist_ok=True)
            json.dump(state, open(STATE, "w"))
            if not TAG:
                training_json()
                pipeline_json()
            if changed_runs:
                subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "dashboard", "explorer.py")],
                               capture_output=True)
            print(time.strftime("%H:%M:%S"), f"{len(files)} files, runs changed: {changed_runs}", flush=True)
        except Exception as e:  # the tunnel can blip; keep going
            print(time.strftime("%H:%M:%S"), "pull failed:", e, flush=True)
        if ONCE:
            return
        time.sleep(EVERY)


if __name__ == "__main__":
    main()
