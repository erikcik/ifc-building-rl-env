"""Phase 5: GRPO with a LoRA adapter on Qwen3.8-27B, in the IFC buildings environment, on one RunPod GPU.

usage (on the pod, $RL/trainenv python):  python train_grpo.py --train-ids train_ids.txt --dev-ids dev_ids.txt
        [--max-steps 30] [--thinking on|off] [--smoke]
Everything lives under $RL (default /opt): RunPod mounts its volume at /workspace, which is the path the tasks use
for the building model inside each rollout's sandbox.

The environment reproduces what the screening harness (verifiers `bash` harness) gives the model, so screen, training
and evaluation see the same task:
  - the same system prompt (harness lines + the conventions) and user question;
  - the same two tools, `bash` and `edit`, with the same descriptions;
  - each rollout's own /workspace (the building model at /workspace/model.ifc) and /tmp, through proot;
  - the same middle-out truncation of long tool output (20,000 bytes);
  - at most 20 tool-calling turns;
  - the same code-only grader (grading.py) as the reward.

Every trainer log line (loss, reward, reward spread, KL, entropy, lengths, tool use, eval) is appended to
$RL/rl_out/training/metrics.jsonl and the run status to status.json; the dashboard's Training page plots them.
A sample of finished rollouts goes to rollouts.jsonl (tool outputs shortened) so the episodes can be read too.
"""
import argparse, asyncio, json, os, random, re, shutil, sys, time, uuid

RL = os.environ.get("RL", "/opt")
# The grader and prompts are plain Python; the package's __init__ imports verifiers, which the training venv lacks.
# Register the package without running its __init__.
import types  # noqa: E402
_pkg = types.ModuleType("ifc_buildings")
_pkg.__path__ = [f"{RL}/rl/environments/ifc_buildings/ifc_buildings"]
sys.modules["ifc_buildings"] = _pkg
from ifc_buildings.grading import extract_answer, grade  # noqa: E402
from ifc_buildings.prompts import SYSTEM_PROMPT  # noqa: E402

HARNESS = ("You are a coding agent. You have access to a bash tool for running shell commands. You also have an edit "
           "tool for single-occurrence string replacement in a file.\n\n")
TASKS = f"{RL}/rl/environments/ifc_buildings/ifc_buildings/tasks"
MODELS = os.environ.get("IFC_MODELS_DIR", f"{RL}/data/ifc")
WORK = f"{RL}/rl_work"
OUT = f"{RL}/rl_out/training"
AGENT_PATH = f"{RL}/agentpy/bin:" + os.environ.get("PATH", "/usr/bin:/bin")
TOOL_OUTPUT_MAX_BYTES = 20_000
COMMAND_TIMEOUT = 300
# Every linear layer of the language model: attention (16 layers), Gated DeltaNet (48) and MLP (64). The checkpoint is
# a vision-language model; "all-linear" would also adapt the 54 vision blocks, which text tasks never use and which
# vLLM (serving with --language-model-only) need not load. Each fused group vLLM packs is adapted whole.
LORA_TARGETS = (r"^(?!.*(visual|mtp)).*layers\.\d+\.(self_attn\.(q_proj|k_proj|v_proj|o_proj)"
                r"|linear_attn\.(in_proj_qkv|in_proj_z|in_proj_a|in_proj_b|out_proj)|mlp\.(gate_proj|up_proj|down_proj))")


def _proot_works() -> bool:
    """proot gives each rollout its own /workspace. Where it cannot run (it crashes under some container setups),
    fall back to rewriting /workspace and /tmp in each command to the rollout's folder, and back in the output."""
    import subprocess
    os.makedirs("/tmp/proot_probe", exist_ok=True)
    try:
        r = subprocess.run(["proot", "-b", "/tmp/proot_probe:/workspace", "-w", "/workspace", "sh", "-c", "pwd"],
                           capture_output=True, text=True, timeout=30)
        return r.returncode == 0 and r.stdout.strip() == "/workspace"
    except Exception:
        return False


PROOT = _proot_works()
print("sandbox:", "proot bind mounts" if PROOT else "path rewriting (proot unavailable)", flush=True)


def truncate(text: str) -> str:
    """The screening harness's middle-out truncation (verifiers harnesses/utils/compaction.py)."""
    data = text.encode()
    if len(data) <= TOOL_OUTPUT_MAX_BYTES:
        return text
    keep = TOOL_OUTPUT_MAX_BYTES // 2
    head, tail = data[:keep].decode(errors="ignore"), data[-keep:].decode(errors="ignore")
    return (f"Warning: truncated output (original token count: {len(text) // 4})\n"
            f"{head}\n[... {len(data) - 2 * keep} bytes truncated ...]\n{tail}")


class IfcEnv:
    """One rollout: a private /workspace holding the task's building model."""

    def reset(self, project, **kwargs) -> None:
        if getattr(self, "dir", None):
            shutil.rmtree(self.dir, ignore_errors=True)
        self.dir = os.path.join(WORK, uuid.uuid4().hex[:12])
        os.makedirs(os.path.join(self.dir, ".tmp"))
        src = os.path.join(MODELS, project, "arc.ifc")
        try:
            os.link(src, os.path.join(self.dir, "model.ifc"))
        except OSError:
            shutil.copy(src, os.path.join(self.dir, "model.ifc"))
        self.calls = 0
        return None

    def _path(self, path: str) -> str:
        if path.startswith("/workspace"):
            path = path[len("/workspace"):].lstrip("/")
        elif path.startswith("/tmp"):
            path = os.path.join(".tmp", path[len("/tmp"):].lstrip("/"))
        return os.path.join(self.dir, path)

    async def bash(self, command: str) -> str:
        """Run a bash command and return its combined stdout and stderr.

        Args:
            command: The bash command to run.

        Returns:
            The command's combined stdout and stderr.
        """
        self.calls += 1
        if PROOT:
            argv = ["proot", "-b", f"{self.dir}:/workspace", "-b", f"{self.dir}/.tmp:/tmp", "-w", "/workspace",
                    "bash", "-c", command]
        else:
            mapped = re.sub(r"/workspace|/tmp(?=/|\b)", lambda m: self.dir if m.group(0) == "/workspace"
                            else f"{self.dir}/.tmp", command)          # one pass: no double rewriting
            argv = ["bash", "-c", mapped]
        proc = await asyncio.create_subprocess_exec(
            *argv, cwd=self.dir, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            env={**os.environ, "PATH": AGENT_PATH, "TMPDIR": f"{self.dir}/.tmp"}, start_new_session=True)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=COMMAND_TIMEOUT)
        except asyncio.TimeoutError:
            proc.kill()
            return f"Command timed out after {COMMAND_TIMEOUT} seconds."
        text = out.decode(errors="replace")
        if not PROOT:                                   # the model only ever sees /workspace paths
            text = text.replace(f"{self.dir}/.tmp", "/tmp").replace(self.dir, "/workspace")
        return truncate(text)

    def edit(self, path: str, old_str: str, new_str: str) -> str:
        """Replace a unique string in a file. old_str must appear exactly once in the file.

        Args:
            path: File path (relative to cwd or absolute).
            old_str: Exact string to find (must appear exactly once).
            new_str: Replacement string.

        Returns:
            A confirmation, or why the replacement was not made.
        """
        self.calls += 1
        full = self._path(path)
        if not os.path.isfile(full):
            return f"Error: {path} does not exist."
        text = open(full, encoding="utf-8", errors="replace").read()
        n = text.count(old_str)
        if n != 1:
            return f"Error: old_str appears {n} times in {path}; it must appear exactly once."
        open(full, "w", encoding="utf-8").write(text.replace(old_str, new_str, 1))
        return f"Replaced 1 occurrence in {path}."


def last_text(completion) -> str:
    """The final assistant message of a (multi-turn) completion."""
    if isinstance(completion, str):
        return completion
    for msg in reversed(completion):
        if msg.get("role") == "assistant" and msg.get("content"):
            c = msg["content"]
            return c if isinstance(c, str) else " ".join(p.get("text", "") for p in c if isinstance(p, dict))
    return ""


ROLLOUT_LOG = None


def correct(completions, answer_type, key, task_id, environments=None, trainer_state=None, **kwargs):
    """Reward: 1.0 if the final <answer> is right under the grader, else 0.0. Also logs a sample of rollouts."""
    rewards = [grade(last_text(c), t, json.loads(k)) for c, t, k in zip(completions, answer_type, key)]
    step = getattr(trainer_state, "global_step", None)
    if ROLLOUT_LOG:                                               # a quarter of the rollouts, shortened
        with open(ROLLOUT_LOG, "a") as fh:
            for c, r, tid in zip(completions, rewards, task_id):
                if random.random() >= 0.25:
                    continue
                msgs = c if isinstance(c, list) else [{"role": "assistant", "content": c}]
                short = [{**m, "content": (m.get("content") or "")[:1500] if isinstance(m.get("content"), str)
                          else m.get("content")} for m in msgs]
                fh.write(json.dumps({"step": step, "task_id": tid, "reward": r,
                                     "answer": extract_answer(last_text(c)), "messages": short}) + "\n")
    for env in environments or []:
        shutil.rmtree(getattr(env, "dir", "") or "/nonexistent", ignore_errors=True)
    return rewards


def rows(split_ids):
    tasks = {}
    for s in ("train", "dev", "test"):
        for line in open(f"{TASKS}/{s}.jsonl"):
            t = json.loads(line)
            tasks[t["id"]] = t
    out = []
    for tid in split_ids:
        t = tasks[tid]
        out.append({"prompt": [{"role": "system", "content": HARNESS + SYSTEM_PROMPT},
                               {"role": "user", "content": t["question"]}],
                    "project": t["project"], "answer_type": t["answer_type"], "key": json.dumps(t["key"]),
                    "task_id": tid, "family": t["family"]})
    return out


def main():
    global ROLLOUT_LOG
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-ids", required=True)
    ap.add_argument("--dev-ids", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3.8-27B")
    ap.add_argument("--max-steps", type=int, default=14)
    ap.add_argument("--thinking", choices=["on", "off"], default="on")
    ap.add_argument("--max-completion", type=int, default=16384)
    ap.add_argument("--lr", type=float, default=1e-5)
    ap.add_argument("--tasks-per-step", type=int, default=8, help="task groups (x 8 tries) per optimizer step")
    ap.add_argument("--dev-tasks", type=int, default=0, help="evaluate on the first N dev tasks (0 = all)")
    ap.add_argument("--eval-every", type=int, default=3, help="dev evaluation every N steps (0 = none)")
    ap.add_argument("--num-iterations", type=int, default=1, help="optimizer steps per generated batch (GRPO's mu)")
    ap.add_argument("--save-every", type=int, default=5, help="save the adapter every N steps")
    ap.add_argument("--smoke", action="store_true", help="2 steps on 2 tasks: checks the pipeline end to end")
    ap.add_argument("--deadline", type=float, default=0,
                    help="unix time: stop after the step that crosses it and save the adapter (budget guard)")
    a = ap.parse_args()

    from datasets import Dataset
    from peft import LoraConfig
    from transformers import TrainerCallback
    from trl import GRPOConfig, GRPOTrainer

    os.makedirs(OUT, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    run = "smoke" if a.smoke else time.strftime("run-%m%d-%H%M")
    metrics_f = os.path.join(OUT, "metrics.jsonl" if not a.smoke else "smoke_metrics.jsonl")
    status_f = os.path.join(OUT, "status.json" if not a.smoke else "smoke_status.json")
    ROLLOUT_LOG = os.path.join(OUT, "rollouts.jsonl" if not a.smoke else "smoke_rollouts.jsonl")
    train_ids = open(a.train_ids).read().split()
    dev_ids = open(a.dev_ids).read().split()
    if a.dev_tasks:
        dev_ids = dev_ids[:a.dev_tasks]
    if a.smoke:
        train_ids, dev_ids, a.max_steps, a.tasks_per_step = train_ids[:2], dev_ids[:2], 2, 2

    gens = 8
    config = dict(model=a.model, run=run, train_tasks=len(train_ids), dev_tasks=len(dev_ids), max_steps=a.max_steps,
                  num_generations=gens, tasks_per_step=a.tasks_per_step, thinking=a.thinking,
                  max_completion_length=a.max_completion, max_turns=20, learning_rate=a.lr, lora_r=32,
                  lora_alpha=64, beta=0.001, loss_type="dapo", eval_every=a.eval_every if not a.smoke else 1,
                  num_iterations=a.num_iterations,
                  deadline=a.deadline)
    tasks_per_step = config["tasks_per_step"]

    def status(state, **extra):
        json.dump({"status": state, "config": config, "updated": time.time(), **extra}, open(status_f, "w"))

    class Stream(TrainerCallback):
        """Append every log line to metrics.jsonl (train and eval), and keep status.json current."""

        def on_train_begin(self, args, state, control, **kw):
            self.t0 = time.time()
            status("running", step=0, started=self.t0)

        def on_log(self, args, state, control, logs=None, **kw):
            row = {"kind": "eval" if any(k.startswith("eval_") for k in (logs or {})) else "train",
                   "step": state.global_step, "time": time.time(), **(logs or {})}
            with open(metrics_f, "a") as fh:
                fh.write(json.dumps(row) + "\n")
            status("running", step=state.global_step, started=self.t0)

        def on_step_end(self, args, state, control, **kw):
            # Budget guard, predictive: stop when the next step (plus its dev evaluation, if one is due) would cross
            # the deadline, so the final test still fits in the money left.
            now = time.time()
            self.longest = max(getattr(self, "longest", 0.0), now - getattr(self, "last", self.t0))
            self.last = now
            deadline = a.deadline
            try:                                           # $RL/rl_out/deadline.txt overrides it while running
                deadline = float(open(f"{RL}/rl_out/deadline.txt").read().strip())
            except (OSError, ValueError):
                pass
            if deadline and now + self.longest > deadline:
                control.should_training_stop = True
                control.should_save = True
                status("stopping (deadline)", step=state.global_step, started=self.t0)

        def on_train_end(self, args, state, control, **kw):
            status("finished", step=state.global_step, started=self.t0, ended=time.time())

    args = GRPOConfig(
        output_dir=f"{RL}/ckpt/{run}",
        max_steps=a.max_steps,
        learning_rate=a.lr,
        lr_scheduler_type="constant",
        per_device_train_batch_size=1,
        gradient_accumulation_steps=tasks_per_step * gens,     # one optimizer step = tasks_per_step tasks x 8 tries
        num_generations=gens,
        num_generations_eval=2,
        max_completion_length=a.max_completion,
        max_tool_calling_iterations=20,
        chat_template_kwargs={"enable_thinking": a.thinking == "on"},
        temperature=1.0, top_p=0.95, top_k=20,          # the model card's thinking-mode sampling (eval uses the same)
        use_vllm=True,
        vllm_mode="colocate",
        vllm_gpu_memory_utilization=0.50,             # one H200 (141 GB): vLLM's copy + KV; sleeps during updates
        vllm_max_model_length=32768,
        vllm_enable_sleep_mode=True,
        # vLLM and the trainer compute slightly different token probabilities; TRL corrects with importance weights.
        # Its default weighs each whole episode by the product of its token ratios: over ~5k-token episodes that
        # product swung from 0.0001 to 1.6 in the first run, so some episodes barely counted. Clip per token instead.
        vllm_importance_sampling_mode="token_truncate",
        beta=config["beta"],
        loss_type=config["loss_type"],
        bf16=True,
        gradient_checkpointing=True,
        model_init_kwargs={"dtype": "bfloat16"},
        logging_steps=1,
        num_iterations=a.num_iterations,
        eval_strategy="steps" if config["eval_every"] else "no",
        eval_steps=config["eval_every"] or None,
        per_device_eval_batch_size=len(dev_ids) * 2,  # every dev task x 2 tries in one generation wave
        save_strategy="steps",
        save_steps=a.save_every,
        save_total_limit=4,
        report_to="none",
        remove_unused_columns=False,
    )
    class Trainer(GRPOTrainer):
        def prediction_step(self, model, inputs, prediction_loss_only, ignore_keys=None):
            """Dev evaluation = generate the dev rollouts, grade them, log reward, lengths and tool use (TRL records
            these as eval_* metrics while generating). TRL would then compute the GRPO loss over the whole eval
            batch in a single forward pass: 64 multi-turn episodes at once does not fit next to a 27B model, and
            the GRPO loss on dev rollouts says nothing (it is an advantage-weighted log-likelihood near 0). Skip it;
            returning no loss makes the Trainer log no eval_loss."""
            self._prepare_inputs(inputs)
            return None, None, None

    status("loading", step=0)
    trainer = Trainer(
        model=a.model,
        args=args,
        train_dataset=Dataset.from_list(rows(train_ids)),
        eval_dataset=Dataset.from_list(rows(dev_ids)),
        reward_funcs=correct,
        environment_factory=IfcEnv,
        peft_config=LoraConfig(r=32, lora_alpha=64, lora_dropout=0.0, target_modules=LORA_TARGETS,
                               task_type="CAUSAL_LM"),
        callbacks=[Stream()],
    )
    status("starting", step=0)
    try:
        trainer.train()
        trainer.save_model(f"{RL}/ckpt/{run}/final")
    except Exception as e:
        status("failed", error=repr(e)[-2000:])
        raise


if __name__ == "__main__":
    main()
