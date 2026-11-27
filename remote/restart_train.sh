#!/bin/bash
# Restart training: stop the running trainer, keep its logs aside, relaunch with the given train-id file.
# usage: nohup bash restart_train.sh <train-ids file> [extra train_grpo.py flags] > $RL/rl_out/logs/restart.log 2>&1 &
RL=/opt; IDS=$1
kill $(pgrep -f '^/opt/trainenv/bin/python train_grpo.py') 2>/dev/null
for i in $(seq 60); do pgrep -f '^/opt/trainenv/bin/python train_grpo.py' >/dev/null || break; sleep 2; done
for i in $(seq 60); do u=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1); [ "$u" -lt 2000 ] && break; sleep 3; done
mkdir -p $RL/rl_out/aborted && T=$(date -u +%H%M)
for f in metrics.jsonl status.json rollouts.jsonl; do [ -f $RL/rl_out/training/$f ] && mv $RL/rl_out/training/$f $RL/rl_out/aborted/${T}_$f; done
[ -f $RL/rl_out/logs/train.log ] && mv $RL/rl_out/logs/train.log $RL/rl_out/aborted/${T}_train.log
rm -rf $RL/rl_work/*
echo "$(date -u +%T) GPU $u MiB; relaunching with $IDS"
cd $RL/rl/remote
RL=$RL IFC_MODELS_DIR=$RL/data/ifc HF_HOME=$RL/hf HF_HUB_OFFLINE=1 exec $RL/trainenv/bin/python train_grpo.py \
  --train-ids $IDS --dev-ids dev_ids.txt --max-steps 14 --thinking on --tasks-per-step 4 --dev-tasks 16 \
  --deadline $(cat $RL/rl_out/deadline.txt) "${@:2}" > $RL/rl_out/logs/train.log 2>&1
