"""Freeze the two RunPod pods' logs into the dashboard, so /training renders without either pod.

usage: python scripts/dashboard/snapshot.py

Reads what scripts/remote/pull.py mirrored into data/remote (pod A: baseline test, training, final test) and
data/remote_b (pod B: checkpoint tests) and writes web/src/data/pod_a_snapshot.json and pod_b_snapshot.json:
{relative path: file text}. Long logs keep only their tail; the page reads nothing else from them.
"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "web", "src", "data")

PODS = {
    "pod_a_snapshot.json": ("remote", {
        "logs/eval_baseline_test.log": None,
        "logs/eval_final_test.log": None,
        "logs/eval_final_rest.log": None,
        "logs/train.log": 20000,
        "logs/final_eval.log": 4000,
        "training/status.json": None,
        "training/metrics.jsonl": None,
    }),
    # Pod B's share of the final test (eval_final_b.log) was stopped part-way and is not used; see docs/phase5-log.md.
    "pod_b_snapshot.json": ("remote_b", {
        "logs/eval_ckpt2.log": None,
        "logs/eval_ckpt4.log": None,
    }),
}

for name, (src, files) in PODS.items():
    snap = {}
    for rel, last in files.items():
        text = open(os.path.join(ROOT, "data", src, rel), encoding="utf-8", errors="replace").read()
        snap[rel] = text[-last:] if last else text
    with open(os.path.join(OUT, name), "w") as f:
        json.dump(snap, f)
    print(f"{name}: {', '.join(f'{k} {len(v)}' for k, v in snap.items())}")
