import { Phase5Results } from "@/components/results";
import { PipelineStatus, TrainingStatus } from "@/components/training";
import { metricsSnapshot, pipelineSnapshot } from "@/lib/snapshot";

export const metadata = { title: "Training · RL Environment Showcase" };

export default function TrainingPage() {
  return (
    <main className="mx-auto flex max-w-[1100px] flex-col gap-5 px-4 pb-12 pt-6">
      <header>
        <h1 className="text-[22px] font-semibold tracking-tight">Training (Phase 5)</h1>
        <p className="mt-1 text-sm text-muted">
          GRPO with a LoRA adapter on Qwen3.8-27B, on two RunPod H200s, over the IFC train buildings. The test buildings were
          used only for the before/after below; no choice during training looked at them.
        </p>
      </header>
      <Phase5Results />
      <PipelineStatus p={pipelineSnapshot()} />
      <TrainingStatus snap={metricsSnapshot()} />
    </main>
  );
}
