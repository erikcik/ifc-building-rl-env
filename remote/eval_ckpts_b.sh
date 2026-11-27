#!/bin/bash
# Second pod: test training checkpoints as the main pod publishes them, then run this pod's share of the final test.
# Same harness, sampling and vLLM settings as the baseline; checkpoints are merged into the model like the final one.
# usage: RL=/opt nohup bash eval_ckpts_b.sh <main pod file-server URL with token> > $RL/rl_out/logs/eval_b.log 2>&1 &
RL=${RL:-/opt}; SRC=${1%/}/share; UA="rl-showcase-puller/1.0"
export HF_HOME=$RL/hf HF_HUB_OFFLINE=1 VLLM_API_KEY=EMPTY IFC_MODELS_DIR=$RL/data/ifc PATH=$RL/agentpy/bin:$PATH
export UV_CACHE_DIR=$RL/uvcache PIP_CACHE_DIR=$RL/pipcache
have() { curl -sf -o /dev/null -A "$UA" "$SRC/$1/adapter_config.json"; }
fetch() {  # <name>: download an adapter into $RL/adapters/<name>
  mkdir -p $RL/adapters/$1
  curl -sfL -A "$UA" "$SRC/$1/adapter_model.safetensors" -o $RL/adapters/$1/adapter_model.safetensors &&
  curl -sfL -A "$UA" "$SRC/$1/adapter_config.json" -o $RL/adapters/$1/adapter_config.json
}
serve() {  # <adapter name> <served model name>
  rm -rf $RL/merged
  $RL/trainenv/bin/python $RL/rl/remote/merge_adapter.py $RL/adapters/$1 $RL/merged --device cuda || return 1
  nohup $RL/trainenv/bin/vllm serve $RL/merged --served-model-name $2 --port 8000 --max-model-len 65536 \
    --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder --language-model-only \
    --gpu-memory-utilization 0.90 --max-num-seqs 96 > $RL/rl_out/logs/vllm_$1.log 2>&1 &
  until curl -s 127.0.0.1:8000/v1/models > /dev/null; do sleep 10; done
}
unserve() {
  pkill -f '^/opt/trainenv/bin/python /opt/trainenv/bin/vllm serve'
  while nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | awk '{exit !($1 > 2000)}'; do sleep 5; done
}
until [ -f $RL/rl_out/logs/SETUP_DONE ]; do sleep 20; done
# The bash harness installs its chat program with uv; build that environment on the host, never inside proot.
mkdir -p ${HOME}/.cache/verifiers/runtimes/scripts
for s in $(curl -sf -A "$UA" "$SRC/scripts.txt"); do
  curl -sfL -A "$UA" "$SRC/scripts/$s" -o ${HOME}/.cache/verifiers/runtimes/scripts/$s && uv sync --script ${HOME}/.cache/verifiers/runtimes/scripts/$s -q --no-config
done
cd $RL/rl
for N in 2 4; do
  until have ckpt-$N || have final; do sleep 30; done
  have ckpt-$N || break                                   # training ended first: go straight to the final test
  echo "$(date -u +%T) checkpoint after $N updates: testing"
  fetch ckpt-$N && serve ckpt-$N qwen3.8-27b-grpo-step$N || { echo "checkpoint $N FAILED"; unserve; continue; }
  $RL/vfenv/bin/vf-run @ remote/test_27b.toml -m qwen3.8-27b-grpo-step$N -o $RL/rl_out/runs -r 1 -c 77 \
    --select.include.ids $(cat remote/test_ids_hard.txt) > $RL/rl_out/logs/eval_ckpt$N.log 2>&1
  echo "$(date -u +%T) step $N: $(tail -1 $RL/rl_out/logs/eval_ckpt$N.log)"
  unserve
done
until have final; do sleep 30; done
echo "$(date -u +%T) final adapter: this pod's share of the final test"
fetch final && serve final qwen3.8-27b-grpo || { echo "final FAILED"; exit 1; }
$RL/vfenv/bin/vf-run @ remote/test_27b.toml -m qwen3.8-27b-grpo -o $RL/rl_out/runs -r 2 -c 96 \
  --select.include.ids $(cat remote/test_ids_hard_b.txt) > $RL/rl_out/logs/eval_final_b.log 2>&1
echo "$(date -u +%T) final share done: $(tail -1 $RL/rl_out/logs/eval_final_b.log)"
touch $RL/rl_out/logs/FINAL_B_DONE
