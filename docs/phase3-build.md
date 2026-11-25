# Phase 3: the environment, built and validated

Checkpoint 3, 29 Nov 2026. Package: `environments/swiss_dwellings/` (Prime Intellect `verifiers` 0.4.1, the v1 API).

## What was built

| File | What it does |
|---|---|
| `swiss_dwellings/taskset.py` | the taskset: `setup` copies the task's site file to `/workspace/site.csv` in a Docker sandbox; `correct` is the reward; `validate` is the model-free check |
| `swiss_dwellings/prompts.py` | the system prompt and the conventions (the generator asserts they're identical to its own copy) |
| `swiss_dwellings/grading.py` | the code-only grader: number / integer / id-list rules and a guard against several numbers |
| `swiss_dwellings/reference.py` | an independent reference solver, written from the conventions text and sharing no code with the generator |
| `swiss_dwellings/tasks/*.jsonl` | 3,849 train / 499 dev / 788 test tasks, balanced so no answer is more than 35% of its family |
| `docker/Dockerfile` | the agent's sandbox: `python:3.12-slim` + pandas 2.3.3 + shapely 2.1.2 (`swiss-dwellings-agent:0.1`) |
| `tests/test_grading.py` | 27 grader tests |
| `configs/smoke.toml` | the smoke-test run config (no secrets; the key comes from the environment) |

**One change from the Phase 2 design:** the model's tool is now the `bash` harness's shell, not a custom
`run_python` tool. In `verifiers` v1, the harness supplies the tools, so the same environment also runs under
other harnesses (Claude Code, Codex, OpenCode, Pi). That's the "bring your own harness" shape labs want (guide §4.8).

## Checks

| Check | Result |
|---|---|
| Grader unit tests | **27 / 27 pass** |
| Independent reference solver vs the generator's key, on every task | **5,136 / 5,136 agree** (train 3,849, dev 499, test 788) |
| `vf-validate` in Docker, all dev tasks: the reference answer must score 1.0 (gold), an untouched attempt 0.0 (noop) | **gold 499 / 499, noop 499 / 499** (re-run on the rebalanced set) |
| End-to-end smoke test with a model (`vf-run`, `bash` harness, Docker, free `nvidia/nemotron-3-ultra-550b-a55b:free`) | **3 / 3 rewarded 1.0**, in 3–4 turns each; transcript read: the model loaded the CSV, filtered with pandas and computed the areas itself |

**Fixed after the first build:** the balancing trimmed the second-largest answer group too, which let F3's most
common answer reach 42%. It now trims only the over-represented answer, so every family and split is at or under
35%. That cut the set from 5,518 to 5,136 tasks (F3 shrank most), and every check was re-run on the new set.

**Fixed along the way:** 2,044 apartment rows have usage COMMERCIAL, PLACEHOLDER or JANITOR. The generator counted
only RESIDENTIAL rows, but the conventions didn't say so. They do now. This is the kind of mismatch the
independent solver exists to catch.

## How to run it

```bash
.venv/bin/pip install -e environments/swiss_dwellings
docker build -t swiss-dwellings-agent:0.1 environments/swiss_dwellings/docker
export SWISS_SITES_DIR=$PWD/data/sites            # the per-site CSVs (gitignored)
.venv/bin/vf-validate swiss-dwellings --runtime.type docker -c 8          # gold + noop checks
set -a; . ~/.config/rl-env-showcase/env; set +a  # OPENROUTER_API_KEY, kept outside the repo
.venv/bin/vf-run @ configs/smoke.toml -m nvidia/nemotron-3-ultra-550b-a55b:free -s -n 3 -r 1 -o data/runs
```

## Notes for the next phases

- **Phase 4 (difficulty screen) runs on dev tasks** through OpenRouter: Claude Haiku 5.5 across all of them, a
  Sonnet 5.5 slice, and Qwen3.8-27B before training. The OpenRouter **account balance is about $20.62**, and that,
  not the key's $50 limit, is the real ceiling. Measure the token counts on 10 tasks first, then project the cost.
- **Phase 5 (hosted training)** needs the site files where Prime's evaluator can read them (they're 1 GB, so not
  in the package), e.g. a dataset or volume that `setup` fetches from. The sandbox image also has to be pushed to
  a registry Prime can pull from.
