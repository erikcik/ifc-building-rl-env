"""Merge a trained LoRA adapter into Qwen3.8-27B and save a full checkpoint that vLLM serves like the base model.

usage: python merge_adapter.py <adapter dir | --dummy> <out dir> [--device cuda|cpu]
Every file of the base snapshot except its weights (tokenizer, chat template, processor configs) is copied, so the
merged model sees exactly the prompt the base model saw. The saved parameter names are then checked against the base
checkpoint's, which is what vLLM looks up. --dummy merges an untrained adapter on the training targets (a no-op),
to test the whole path before an adapter exists.
"""
import glob, json, os, shutil, sys, time

import torch
from huggingface_hub import snapshot_download
from peft import PeftModel
from transformers import AutoConfig
import transformers

adapter, out = sys.argv[1], sys.argv[2]
device = sys.argv[sys.argv.index("--device") + 1] if "--device" in sys.argv else "cuda"
t0 = time.time()
base_dir = snapshot_download("Qwen/Qwen3.8-27B", local_files_only=True)
cfg = AutoConfig.from_pretrained(base_dir)
cls = getattr(transformers, cfg.architectures[0])
model = cls.from_pretrained(base_dir, dtype=torch.bfloat16, device_map=device)
print(f"base loaded on {device} in {time.time() - t0:.0f}s", flush=True)
if adapter == "--dummy":
    from peft import LoraConfig, get_peft_model
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "train_grpo.py")).read()
    ns = {}
    exec("LORA_TARGETS = " + src.split("LORA_TARGETS = ")[1].split("\n\n")[0], ns)
    model = get_peft_model(model, LoraConfig(r=32, lora_alpha=64, target_modules=ns["LORA_TARGETS"],
                                             task_type="CAUSAL_LM")).merge_and_unload()
else:
    model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
print(f"merged in {time.time() - t0:.0f}s", flush=True)
os.makedirs(out, exist_ok=True)
for f in os.listdir(base_dir):
    if not (f.endswith(".safetensors") or f == "model.safetensors.index.json"):
        shutil.copy(os.path.join(base_dir, f), os.path.join(out, f))
model.save_pretrained(out, safe_serialization=True, max_shard_size="5GB")
print(f"saved to {out} in {time.time() - t0:.0f}s", flush=True)

# vLLM looks weights up by the base checkpoint's names: every non-MTP base name must be in the merged checkpoint.
base_keys = set(json.load(open(os.path.join(base_dir, "model.safetensors.index.json")))["weight_map"])
idx = os.path.join(out, "model.safetensors.index.json")
new_keys = set(json.load(open(idx))["weight_map"]) if os.path.exists(idx) else set()
missing = sorted(k for k in base_keys - new_keys if not k.startswith("mtp."))
extra = sorted(new_keys - base_keys)
print(f"names: base {len(base_keys)}, merged {len(new_keys)}, missing (non-MTP) {len(missing)}, extra {len(extra)}")
print("missing sample:", missing[:5], "extra sample:", extra[:5], flush=True)
sys.exit(1 if missing or extra else 0)
