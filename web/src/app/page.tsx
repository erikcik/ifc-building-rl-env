import data from "@/data/dashboard.json";
import type { Dashboard } from "@/lib/types";
import { ChecksTable, FamiliesTable, IfcFamiliesTable, PhaseTracker, Pipeline, Section, StatTiles } from "@/components/sections";
import { EpisodeViewer, SampleTasks } from "@/components/interactive";
import { ScreenResults } from "@/components/screen";
import { VarianceResults } from "@/components/variance";

const d = data as unknown as Dashboard;

export default function Home() {
  return (
    <main className="mx-auto flex max-w-[980px] flex-col gap-7 px-4 pb-12 pt-7">
      <header>
        <h1 className="text-[22px] font-semibold tracking-tight">RL environment showcase: building data</h1>
        <p className="mt-1 text-sm text-muted">
          RL environments built from raw architecture data (Swiss Dwellings floor plans first, then real IFC BIM
          models), validated end to end and screened for difficulty before RL-training Qwen3.8-27B in them. The
          held-out result is on the{" "}
          <a href="/training" className="font-medium text-primary underline-offset-2 hover:underline">
            training page
          </a>
          .
        </p>
        <p className="mt-2 text-sm">
          <a href="/tasks" className="font-medium text-primary underline-offset-2 hover:underline">
            Open the task explorer
          </a>{" "}
          <span className="text-muted">for every task, every trial and each trial step by step.</span>
        </p>
      </header>

      <Section title="Where the project is">
        <PhaseTracker phases={d.phases} />
      </Section>

      <Section title="World 1 data: Swiss Dwellings">
        <StatTiles stats={d.stats} />
      </Section>

      <Section title="How one task runs (Swiss Dwellings)">
        <Pipeline flow={d.flow} />
      </Section>

      <Section title="Checks (Swiss Dwellings)" note="everything that has to be true before any money is spent on models">
        <ChecksTable checks={d.checks} />
      </Section>

      <Section title="Six task families (Swiss Dwellings)" note="predicted solve rates are guesses; the difficulty screen measures them">
        <FamiliesTable families={d.families} />
      </Section>

      <Section title="Sample tasks (Swiss Dwellings, dev split)">
        <SampleTasks samples={d.samples} />
      </Section>

      <Section title="Smoke test, step by step (Swiss Dwellings)" note={`${d.model} · each attempt as the model ran it`}>
        <EpisodeViewer episodes={d.episodes} />
      </Section>

      {d.ifc ? (
        <Section
          title="World 2: IFC building models"
          note="20 real BIM exports; every rule is a definition, and each task is picked where a shortcut gives a different answer"
        >
          <div className="flex flex-col gap-4">
            <StatTiles stats={d.ifc.stats} />
            <IfcFamiliesTable families={d.ifc.families} />
            <ChecksTable checks={d.ifc.checks} />
          </div>
        </Section>
      ) : null}

      {d.variance ? (
        <Section
          title="Task difficulty spread (Phase 4c)"
          note="per-task share of tries solved, IFC train + dev buildings; every answer key checked by an independent solver"
        >
          <VarianceResults models={d.variance} />
        </Section>
      ) : null}

      <Section
        title="Difficulty screen (Phase 4): both worlds"
        note={
          d.screen
            ? `dev tasks, screened through OpenRouter in Docker sandboxes · updated ${d.screen.generated.replace("T", " ")} UTC`
            : "running: results appear here when the screen finishes"
        }
      >
        {d.screen ? <ScreenResults screen={d.screen} /> : null}
      </Section>
    </main>
  );
}
