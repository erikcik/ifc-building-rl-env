#!/bin/bash
# Main pod: copy each finished training checkpoint's adapter (no optimizer state) into rl_out/share/, where the
# second pod fetches it through the file server. adapter_config.json is copied last: its presence means complete.
# usage: RL=/opt nohup bash publish_ckpts.sh <run name> > $RL/rl_out/logs/publish.log 2>&1 &
RL=${RL:-/opt}; RUN=$1; SHARE=$RL/rl_out/share
publish() {  # <checkpoint dir> <name>
  [ -f "$SHARE/$2/adapter_config.json" ] && return
  mkdir -p "$SHARE/$2.tmp" && cp "$1/adapter_model.safetensors" "$SHARE/$2.tmp/" && cp "$1/adapter_config.json" "$SHARE/$2.tmp/" \
    && rm -rf "$SHARE/$2" && mv "$SHARE/$2.tmp" "$SHARE/$2" && echo "$(date -u +%T) published $2"
}
while true; do
  for d in $RL/ckpt/$RUN/checkpoint-*; do
    [ -f "$d/trainer_state.json" ] && publish "$d" "ckpt-${d##*-}"      # trainer_state.json is written last
  done
  [ -f $RL/ckpt/$RUN/final/adapter_config.json ] && { sleep 5; publish $RL/ckpt/$RUN/final final; exit 0; }
  sleep 20
done
