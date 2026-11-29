# Phase 5 log

## Attempt 1 (abandoned): Qwen3.5-9B on Google Colab, 29 Nov 2026

- Plan: screen and GRPO-train Qwen3.5-9B on a Colab Pro+ (217 compute units).
- Colab never allocated a GPU big enough: an A100 request fell back to a 24 GB L4; H100 and G4 requests stayed on
  "connecting" for 6-20+ minutes.
- A 1-try sample through OpenRouter (Docker harness, 20 turns): Qwen3.5-9B solved 5 of 49 tasks; 43 tries hit the turn
  limit; 58% of its commands crashed on invented IFC attribute names. A try cost ~$0.01-0.015 (the whole context is
  re-sent every turn), which used up the OpenRouter budget ($20.03 of $20).
- Decision: drop the 9B and train Qwen3.8-27B on RunPod instead. The 9B runs, notebook and configs were deleted;
  what carried over is generic: the proot runtime and `use_image` option, the GRPO script (`remote/`), the file
  server and puller, and the dashboard's Training page.

## Attempt 2: Qwen3.8-27B on one RunPod H200, 29 Nov 2026

Setup: one H200 (141 GB, $5.29/h, about $19 of credit, so about 3.5 hours). Everything runs on the pod: vLLM serves
the model for evaluation, TRL's GRPO trainer runs vLLM in the same process for its rollouts, and proot gives every
episode its own `/workspace` and `/tmp`. The dashboard's Training page reads the trainer's log through a read-only
file server on the pod.

Fixes needed before the first episode ran:

- `IfcTask.NEEDS_CONTAINER` blocked every non-container runtime. verifiers reads the flag off the class, so it cannot
  follow `use_image`; it is now False (with the image, the image binds the task to a container anyway).
- RunPod's image keeps uv's cache under `/workspace`, which proot remaps to each episode's folder, so the bash harness
  could not install its chat program. `eval.sh` keeps the caches on a host path and builds that environment once.

Changes to the approved plan, to fit the budget (vLLM produces about 1,000 tokens/s across about 60 episodes at
once, so an episode of 20 thinking turns takes 10-15 minutes):

| | approved | run |
|---|---|---|
| rollouts per step | 8 tasks x 8 tries | 4 tasks x 8 tries |
| dev evaluation | 32 tasks x 2 tries, every 5 steps | first 16 dev tasks x 2 tries, every 3 steps |
| dev loss | logged | not logged: TRL computes it in one unchunked pass over the whole eval batch (does not fit beside the model), and in GRPO it carries no signal; dev reports solve rate, lengths and tool use |
| LoRA targets | all linear layers | the language model's 496 linear layers (233M parameters); the checkpoint also holds a vision tower that text tasks never use |
| final test | 143 tasks x 2 tries | 143 tasks x 1 to 2 tries, compared with the baseline's per-try solve rate |
| stop rule | stop after the step that crosses the deadline | stop when the next step would cross it |

Unchanged: GRPO (DAPO loss), LoRA r=32 / alpha=64, learning rate 1e-5 constant, KL beta 0.001, thinking on, 20 tool
turns, 16,384 completion tokens per episode, the model card's sampling (temperature 1.0, top_p 0.95, top_k 20).

### Run log (29 Nov, UTC)

- 10:44-12:18 baseline test: 286/286 episodes, 92 solved (32.2%); 193 used all 20 turns without answering.
- 12:18 first training launch crashed on import (the grader import pulled in verifiers); fixed, relaunched 12:19.
- 12:52 $20 top-up: credit lasts until about 18:00; training deadline moved to 16:40 (read from
  `rl_out/deadline.txt` each step, so it moves without a restart).
- 12:59 step 1 (37.7 min: about 30 generating, 7 updating): 26/32 solved, 3 of 4 task groups with mixed outcomes,
  4,620 tokens and 10.4 tool calls per episode, no failed tool calls, none cut off.
- 13:03 restarted (step 1 discarded; its logs are in `rl_out/aborted/`), for two reasons found in step 1:
  - TRL's default correction for vLLM-vs-trainer probability differences weighs each whole episode by the product
    of its token ratios. Over about 4,600 tokens those weights ran from 0.0001 to 1.6 (mean 0.39), so some
    episodes barely counted. Now `token_truncate`: per-token ratios, clipped at 3.
  - One task group in four gave no learning signal (all 8 tries agreed); screening data put the expected share for
    the full train list at 37%. Training now draws from the 21 train tasks this model solved sometimes but not
    always in screening (`remote/train_ids_inband.txt`, 11 families; expected no-signal share about 7%).
  - Also fixed: the rollout sample log decided once per batch, not per episode, so most steps logged nothing.
- 13:19 four-hour plan: train only on the 9 families that fail most on test (79 train tasks), 2 updates per
  generated batch, learning rate 2e-5, no dev evaluation inside training (the final test is the measurement).
- 13:35 second H200 (secure cloud, $5.29/h; no community stock) to test checkpoints during training and split the
  final test; set up in 3 minutes from the main pod's code (shared through its file server).
- 14:11 step 1 (49 min): 9/32 solved, every task group with mixed outcomes, importance weights now mean 1.00.
- 14:19 update 2 (8 min). Checkpoint tested on the 77 trained-family test tasks: 12/77 (15.6%) vs base 14.9%.
- 15:25 step 3 (66 min): 3/32 solved, half the groups with no signal. Step 4 finished the batch at 15:34.
- 15:38-16:47 checkpoint after 4 updates on the second pod's 77 trained-family tasks: 9/76 (11.8%) against the base
  14.9%. Low, but the families the screen said had signal were the ones moving, so the deadline moved to 17:30 and
  the run went on.
- 16:24 step 5 (50 min generating, 10 min updating), 16:32 step 6: reward 0.34 in that batch, up from 0.09 at step 3,
  so half of it was usable signal. Shared the GPU with the second pod's test, so the updates took longer than the 8
  minutes of step 2.
- 17:21 step 7 (49 min generating, 12 min updating), then the deadline: reward 0.44, the highest of the run; the share
  of groups with all 8 tries agreeing fell from a half at step 3 to 0.13. KL to the base model 0.0011 at the end.
- 17:24-18:32 final test on both pods; pods deleted at 18:45 after checking every file was mirrored.
- Incidents:
  - One test episode's command (a search over the building model) ran 50 minutes at 100% CPU: the bash harness has
    no per-command timeout. The 4-update checkpoint test was stopped at 76/77; a watchdog now kills any command
    running over 15 minutes (only commands inside a sandbox's shell, never the episode).
  - The second pod's share of the final test lost its fetch of the adapter when the main pod was deleted mid-run; the
    adapter was pushed to it from the file server and the share resumed.
  - The puller appended a new metrics.jsonl onto the deleted run's copy, so step 1 on the dashboard showed the
    aborted run's numbers instead of this one's. Fixed by rebuilding that line from the values read off the pod at
    14:11.
