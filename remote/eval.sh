#!/bin/bash
# Phase 5 evaluation on the pod: the held-out test (or any split) through the same verifiers harness as every screen.
# usage: bash eval.sh <label> <adapter_dir or ""> [extra vf-run args...]
#   label        names the log: $RL/rl_out/logs/eval_<label>.log
#   adapter_dir  a LoRA adapter to serve as "qwen3.8-27b-lora" (omit for the base model)
# vLLM serves the model (tool-call recipe from vLLM's Qwen3.8-27B page); the sandbox is proot (ifc_buildings.runtime).
set -e
RL=${RL:-/opt}
LABEL=$1; ADAPTER=${2:-}; shift; shift || true          # always pass an adapter slot ("" for the base model)
export HF_HOME=$RL/hf VLLM_API_KEY=EMPTY IFC_MODELS_DIR=$RL/data/ifc PATH=$RL/agentpy/bin:$PATH
# RunPod's image puts uv's and pip's caches under /workspace, which proot remaps to each rollout's own folder: every
# rollout would re-download the harness's chat program into its sandbox (and uv's extraction fails under proot).
# Keep the caches on a host path proot leaves alone, and build the harness's uv environment once, outside proot.
export UV_CACHE_DIR=$RL/uvcache PIP_CACHE_DIR=$RL/pipcache
for s in ${HOME}/.cache/verifiers/runtimes/scripts/*.py; do if [ -f "$s" ]; then uv sync --script "$s" -q --no-config; fi; done
LORA_ARGS=""; MODEL="Qwen/Qwen3.8-27B"
if [ -n "$ADAPTER" ]; then LORA_ARGS="--enable-lora --max-lora-rank 32 --lora-modules qwen3.8-27b-lora=$ADAPTER"; MODEL="qwen3.8-27b-lora"; fi
if ! curl -s 127.0.0.1:8000/v1/models > /dev/null; then
  nohup $RL/trainenv/bin/vllm serve Qwen/Qwen3.8-27B --port 8000 --max-model-len 65536 \
    --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder --language-model-only \
    --gpu-memory-utilization 0.90 --max-num-seqs 96 $LORA_ARGS > $RL/rl_out/logs/vllm_$LABEL.log 2>&1 &
  until curl -s 127.0.0.1:8000/v1/models > /dev/null; do sleep 10; done
fi
cd $RL/rl
$RL/vfenv/bin/vf-run @ remote/test_27b.toml -m "$MODEL" -o $RL/rl_out/runs "$@" > $RL/rl_out/logs/eval_$LABEL.log 2>&1
tail -1 $RL/rl_out/logs/eval_$LABEL.log
