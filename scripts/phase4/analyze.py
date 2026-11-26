"""Turn Phase 4 screen runs into data/phase4/screen.json, one block per screening round.

usage: analyze.py <rounds.json> <out.json> [notes.json]
rounds.json: [{"id": "v1", "title": "...", "notes": ["optional, shown under the round"], "families": [{"code": "F1", "name": "...", "pred": {"haiku": "80–95%"}}],
               "runs": [{"id": "haiku", "label": "...", "run_dir": "data/runs/...", "price_in": 0.10, "price_out": 0.50}]}]
Prices are $ per 1M tokens (OpenRouter list prices).

Per task: k = passing tries out of n. Per family and model:
- pass_rate: mean reward over all tries
- in_band:   tasks whose per-try rate is inside the labs' 2-70% band
- zero / always: tasks never / always solved
- hist[k]:   how many tasks were solved k times
"""
import datetime, json, os, sys
from collections import defaultdict

CODE = {"F1_area_sum": "F1", "F2_count_apartments": "F2", "F3_rooms_without_window": "F3",
        "F4_doors_to_largest_room": "F4", "F5_compliance_list": "F5", "F6_floor_most_area": "F6",
        "F7_daylight_rule": "F7", "F8_through_rooms": "F8", "F9_outdoor_ratio": "F9",
        "IF1_doors_on_storey": "IF1", "IF2_narrow_doors": "IF2", "IF3_space_area": "IF3",
        "IF4_door_spaces": "IF4", "IF5_storey_area": "IF5", "IF6_space_windows": "IF6",
        "IF7_door_opening_area": "IF7", "IF8_external_wall_area": "IF8", "IF9_space_most_doors": "IF9",
        "IF9_space_most_windows": "IF9", "IF10_low_daylight_spaces": "IF10", "IF11_narrow_door_list": "IF11",
        "IF12_doors_in_external_walls": "IF12", "IF13_window_wall_ratio": "IF13",
        "IF14_geometric_space_area": "IF14", "IF15_geometric_storey_area": "IF15",
        "IF16_storey_summary": "IF16", "IF17_building_summary": "IF17",
        "IF18_facade_sheet": "IF18"}


def load_run(run_dir):
    per_task, family = defaultdict(list), {}
    tok_in = tok_out = 0
    for line in open(os.path.join(run_dir, "traces.jsonl")):
        ep = json.loads(line)
        d = ep["task"]["data"]
        family[d["id"]] = CODE[d["family"]]
        tok_in += ep.get("num_input_tokens") or 0
        tok_out += ep.get("num_output_tokens") or 0
        r = 0.0
        for tr in ep.get("traces", []):
            c = (tr.get("rewards") or {}).get("correct")
            r = c.get("score", 0.0) if isinstance(c, dict) else (c or 0.0)
        per_task[d["id"]].append(float(r))
    return per_task, family, tok_in, tok_out


def cell(task_rewards, tries):
    if not task_rewards:
        return None
    hist = [0] * (tries + 1)
    in_band = zero = always = 0
    total = n = 0
    for rs in task_rewards.values():
        k = int(round(sum(rs)))
        hist[min(k, tries)] += 1
        in_band += 0.02 <= k / len(rs) <= 0.70
        zero += k == 0
        always += k == len(rs)
        total += sum(rs)
        n += len(rs)
    return {"tasks": len(task_rewards), "tries": tries, "pass_rate": round(total / n, 4),
            "in_band": in_band, "zero": zero, "always": always, "hist": hist}


def model_block(run):
    per_task, family, tin, tout = load_run(run["run_dir"])
    tries = max(len(v) for v in per_task.values())
    complete = {t: v for t, v in per_task.items() if len(v) == tries}     # drop tasks cut off mid-run
    by_fam = defaultdict(dict)
    for tid, rs in complete.items():
        by_fam[family[tid]][tid] = rs
    return {"id": run["id"], "label": run["label"], "tasks": len(complete), "tries": tries,
            "tokens_in": tin, "tokens_out": tout,
            "cost_usd": round((tin * run["price_in"] + tout * run["price_out"]) / 1e6, 4),
            "overall": cell(complete, tries),
            "by_family": {f: cell(v, tries) for f, v in sorted(by_fam.items())}}


def main():
    rounds, out_path = json.load(open(sys.argv[1])), sys.argv[2]
    notes = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else []
    out = []
    for rd in rounds:
        models = [model_block(r) for r in rd["runs"]]
        out.append({"id": rd["id"], "title": rd["title"], "notes": rd.get("notes", []), "families": rd["families"],
                    "models": models})
        print(f"== {rd['title']}")
        for m in models:
            o = m["overall"]
            print(f"  {m['label']}: {m['tasks']} tasks x {m['tries']} tries, solved {o['pass_rate']:.1%}, "
                  f"in band {o['in_band']}, never {o['zero']}, always {o['always']}, ~${m['cost_usd']:.2f}")
            for f, c in m["by_family"].items():
                print(f"     {f}: {c['pass_rate']:.0%} | in band {c['in_band']}/{c['tasks']} | never {c['zero']} "
                      f"| always {c['always']} | hist {c['hist']}")
    json.dump({"generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"),
               "rounds": out, "notes": notes}, open(out_path, "w"), indent=1)


if __name__ == "__main__":
    main()
