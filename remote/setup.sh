#!/bin/bash
# Phase 5 pod setup (RunPod, one H200): environments, the 20 IFC buildings, Qwen3.8-27B weights.
# Everything lives under $RL (/opt): RunPod mounts its volume at /workspace, the path the tasks use in each sandbox.
# usage: RL=/opt bash /opt/rl/remote/setup.sh   (logs to $RL/rl_out/logs/setup.log; writes $RL/rl_out/logs/SETUP_DONE)
set -e
RL=${RL:-/opt}
mkdir -p $RL/rl_out/logs $RL/rl_out/runs $RL/rl_out/training $RL/data/ifc $RL/hf $RL/ckpt $RL/rl_work
exec > >(tee -a $RL/rl_out/logs/setup.log) 2>&1
echo "== $(date -u +%H:%M:%S) apt: proot"
apt-get -qq update > /dev/null && apt-get -qq install -y proot curl > /dev/null && proot --version | head -2
pip -q install uv
echo "== $(date -u +%H:%M:%S) agent python (as in the Docker image)"
uv venv -q $RL/agentpy --python 3.12 && uv pip install -q --python $RL/agentpy/bin/python 'ifcopenshell==0.8.4.post1' 'pandas==2.3.3' numpy
echo "== $(date -u +%H:%M:%S) verifiers"
uv venv -q $RL/vfenv --python 3.12 && uv pip install -q --python $RL/vfenv/bin/python 'verifiers==0.4.1' -e $RL/rl/environments/ifc_buildings
echo "== $(date -u +%H:%M:%S) vLLM + TRL"
uv venv -q $RL/trainenv --python 3.12 && uv pip install -q --python $RL/trainenv/bin/python 'vllm>=0.17' 'transformers>=5.8' trl peft datasets accelerate hf_transfer
# Triton kernels for the Gated DeltaNet layers (48 of 64). Without them transformers falls back to a pure-torch loop over
# 64-token chunks, slow and memory-hungry on 20k-token episodes. vLLM ships its own.
uv pip install -q --python $RL/trainenv/bin/python flash-linear-attention
$RL/trainenv/bin/python -c 'import vllm, trl, peft, transformers, torch; print("vllm", vllm.__version__, "trl", trl.__version__, "peft", peft.__version__, "transformers", transformers.__version__, "torch", torch.__version__, "cuda", torch.cuda.is_available())'
echo "== $(date -u +%H:%M:%S) IFC buildings"
B=https://huggingface.co/datasets/sylvainHellin/ifc-bench/resolve/main/projects
for p in 4351 ac20 city_house_munich dental_clinic digital_hub duplex fantasy_hotel_1 fantasy_hotel_2 \
         fantasy_office_building_1 fantasy_office_building_2 fantasy_office_building_3 fantasy_residential_building_1 \
         fzk_house hitos molio samuel_macalister_sample_house schependomlaan smiley_west wbdg_office west_riverside_hospital; do
  mkdir -p $RL/data/ifc/$p; src=arc.ifc; [ $p = west_riverside_hospital ] && src=arc_ifc4.ifc
  curl -sL --fail -o $RL/data/ifc/$p/arc.ifc $B/$p/$src & pids="$pids $!"
done; wait $pids; du -sh $RL/data/ifc; ls $RL/data/ifc | wc -l     # wait for the downloads only, not the log's tee
echo "== $(date -u +%H:%M:%S) Qwen3.8-27B weights"
HF_HOME=$RL/hf HF_HUB_ENABLE_HF_TRANSFER=1 $RL/trainenv/bin/hf download Qwen/Qwen3.8-27B > /dev/null
du -sh $RL/hf
echo "== $(date -u +%H:%M:%S) done"
touch $RL/rl_out/logs/SETUP_DONE
