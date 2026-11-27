#!/bin/bash
# Phase 5 chain on the pod: wait for the baseline test to finish, stop its vLLM server, start GRPO training.
# usage: nohup bash chain_train.sh <deadline unix time> > $RL/rl_out/logs/chain.log 2>&1 &
RL=${RL:-/opt}; DEADLINE=$1; LOG=$RL/rl_out/logs/eval_baseline_test.log
# Done when vf-run prints its summary line, or when vf-run is gone (a crash prints no summary).
until tail -1 $LOG 2>/dev/null | grep -q 'episodes ok' || ! pgrep -f 'bin/vf-run @' > /dev/null; do sleep 20; done
echo "$(date -u +%T) baseline finished: $(tail -1 $LOG)"
pkill -TERM -f '^/opt/trainenv/bin/python /opt/trainenv/bin/vllm serve'
for i in $(seq 60); do
  used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)
  [ "$used" -lt 2000 ] && break; sleep 5
done
pkill -KILL -f 'VLLM::EngineCore' 2>/dev/null
echo "$(date -u +%T) GPU memory in use: $used MiB; starting training (deadline $(date -u -d @$DEADLINE +%T))"
cd $RL/rl/remote
RL=$RL IFC_MODELS_DIR=$RL/data/ifc HF_HOME=$RL/hf HF_HUB_OFFLINE=1 exec $RL/trainenv/bin/python train_grpo.py \
  --train-ids train_ids.txt --dev-ids dev_ids.txt --max-steps 14 --thinking on --tasks-per-step 4 --dev-tasks 16 \
  --deadline $DEADLINE > $RL/rl_out/logs/train.log 2>&1
