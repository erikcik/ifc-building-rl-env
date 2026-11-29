import { TaskExplorer } from "@/components/explorer";

export const metadata = { title: "Task explorer · RL Environment Showcase" };

export default function TasksPage() {
  return (
    <main className="mx-auto flex max-w-[1100px] flex-col gap-5 px-4 pb-12 pt-6">
      <header>
        <h1 className="text-[22px] font-semibold tracking-tight">Task explorer</h1>
        <p className="mt-1 text-sm text-muted">
          Every task created, every trial a model ran on it, and each trial step by step: what the model saw, the
          commands it ran, what came back, and how it was graded.
        </p>
      </header>
      <TaskExplorer />
    </main>
  );
}
