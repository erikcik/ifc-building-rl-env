#!/bin/bash
# Phase 5 final test, chained after training: merge the adapter, serve the merged model with the baseline's vLLM
# settings, and run the test split through the same verifiers harness as the baseline:
#   - trained families, this pod's share (remote/test_ids_hard_a.txt, 22 of 77 tasks) x 2 tries, as in the baseline;
#     the second pod runs the other 55 (eval_ckpts_b.sh);
#   - the other families (remote/test_ids_rest.txt, 66 tasks) x 1 try, to check nothing regressed.
# usage: nohup bash final_eval.sh <run name> > $RL/rl_out/logs/final_eval.log 2>&1 &
RL=${RL:-/opt}; RUN=$1; ADAPTER=$RL/ckpt/$RUN/final; MERGED=$RL/merged
export HF_HOME=$RL/hf HF_HUB_OFFLINE=1 VLLM_API_KEY=EMPTY IFC_MODELS_DIR=$RL/data/ifc PATH=$RL/agentpy/bin:$PATH
export UV_CACHE_DIR=$RL/uvcache PIP_CACHE_DIR=$RL/pipcache
echo "$(date -u +%T) waiting for training to end"
while pgrep -f '^/opt/trainenv/bin/python train_grpo.py' > /dev/null; do sleep 20; done
[ -d "$ADAPTER" ] || ADAPTER=$(ls -dt $RL/ckpt/$RUN/checkpoint-* 2>/dev/null | head -1)   # crash: newest checkpoint
echo "$(date -u +%T) training ended; adapter $ADAPTER"
for i in $(seq 60); do [ -f $RL/rl_out/share/final/adapter_config.json ] && break; sleep 5; done  # publish_ckpts.sh copies it for the second pod
rm -rf $MERGED
$RL/trainenv/bin/python $RL/rl/remote/merge_adapter.py "$ADAPTER" $MERGED --device cuda || { echo "merge FAILED"; exit 1; }
echo "$(date -u +%T) merged; starting vLLM"
nohup $RL/trainenv/bin/vllm serve $MERGED --served-model-name qwen3.8-27b-grpo --port 8000 --max-model-len 65536 \
  --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder --language-model-only \
  --gpu-memory-utilization 0.90 --max-num-seqs 96 > $RL/rl_out/logs/vllm_final.log 2>&1 &
until curl -s 127.0.0.1:8000/v1/models > /dev/null; do sleep 10; done
echo "$(date -u +%T) vLLM up; running the final test"
cd $RL/rl
$RL/vfenv/bin/vf-run @ remote/test_27b.toml -m qwen3.8-27b-grpo -o $RL/rl_out/runs -r 2 -c 44 \
  --select.include.ids $(cat remote/test_ids_hard_a.txt) > $RL/rl_out/logs/eval_final_test.log 2>&1 &
H=$!
$RL/vfenv/bin/vf-run @ remote/test_27b.toml -m qwen3.8-27b-grpo -o $RL/rl_out/runs -r 1 -c 66 \
  --select.include.ids $(cat remote/test_ids_rest.txt) > $RL/rl_out/logs/eval_final_rest.log 2>&1 &
R=$!
wait $H $R
echo "$(date -u +%T) final test done"; tail -1 $RL/rl_out/logs/eval_final_test.log; tail -1 $RL/rl_out/logs/eval_final_rest.log
touch $RL/rl_out/logs/FINAL_DONE
