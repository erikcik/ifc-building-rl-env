import type { Dashboard, Family, Flow, IfcFamily, Phase } from "@/lib/types";

export function Section({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <div>
        <h2 className="text-[15px] font-semibold tracking-tight">{title}</h2>
        {note ? <p className="mt-0.5 text-[13px] text-muted">{note}</p> : null}
      </div>
      {children}
    </section>
  );
}

const box = "rounded-[10px] border border-border bg-card";

export function PhaseTracker({ phases }: { phases: Phase[] }) {
  return (
    <ol className="grid grid-cols-3 gap-1.5 sm:grid-cols-6">
      {phases.map((p) => {
        const tone =
          p.state === "done"
            ? "border-success/45 bg-success/10"
            : p.state === "active"
              ? "border-dashed border-primary"
              : "border-border";
        return (
          <li key={p.n} className={`rounded-[10px] border px-2.5 py-2 text-xs ${tone}`}>
            <span className="block text-[11px] font-medium text-muted">Phase {p.n}</span>
            {p.title}
            <span className={`mt-1 block text-[11px] ${p.state === "done" ? "text-success" : "text-muted"}`}>
              {p.state === "done" ? "done" : p.state === "active" ? "in progress" : "—"}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

export function StatTiles({ stats }: { stats: Dashboard["stats"] }) {
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {stats.map(([n, label]) => (
        <div key={label} className={`${box} px-3.5 py-3`}>
          <div className="text-[22px] font-semibold tabular-nums">{n}</div>
          <div className="text-xs text-muted">{label}</div>
        </div>
      ))}
    </div>
  );
}

export function Pipeline({ flow }: { flow: Flow[] }) {
  return (
    <div className="flex flex-wrap items-stretch gap-1.5 sm:flex-nowrap">
      {flow.map((f, i) => (
        <div key={f.title} className="flex min-w-0 flex-[1_1_40%] items-stretch gap-1.5 sm:flex-1">
          <div className={`${box} min-w-0 flex-1 px-3 py-2.5 text-xs`}>
            <b className="mb-0.5 block text-[12.5px] font-semibold">{f.title}</b>
            <span className="text-muted">{f.text}</span>
          </div>
          {i < flow.length - 1 ? <span className="hidden self-center text-sm text-muted sm:block">→</span> : null}
        </div>
      ))}
    </div>
  );
}

export function ChecksTable({ checks }: { checks: Dashboard["checks"] }) {
  return (
    <table className="w-full border-collapse text-[12.5px]">
      <tbody>
        {checks.map(([name, result, why]) => (
          <tr key={name} className="border-b border-border">
            <td className="px-2 py-2 align-top">
              {name}
              <div className="mt-0.5 text-[12px] text-muted">{why}</div>
            </td>
            <td className="whitespace-nowrap px-2 py-2 text-right align-top font-semibold tabular-nums text-success">
              {result}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function FamiliesTable({ families }: { families: Family[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[620px] border-collapse text-[12.5px]">
        <thead>
          <tr className="border-b border-border text-left text-muted">
            {["Family", "Difficulty", "Frontier (pred.)", "Qwen3.8-27B (pred.)", "Tasks train / dev / test", "Most common answer"].map(
              (h) => (
                <th key={h} className="px-2 py-1.5 font-medium">
                  {h}
                </th>
              ),
            )}
          </tr>
        </thead>
        <tbody>
          {families.map((f) => (
            <tr key={f.code} className="border-b border-border align-top">
              <td className="px-2 py-2">
                <b>{f.code}</b> {f.name}
                <div className="mt-0.5 text-[12px] text-muted">{f.template}</div>
              </td>
              <td className="px-2 py-2">
                <span className="whitespace-nowrap rounded-full border border-border px-2 py-px text-[11px]">{f.level}</span>
              </td>
              <td className="whitespace-nowrap px-2 py-2 tabular-nums">{f.pred_frontier}</td>
              <td className="whitespace-nowrap px-2 py-2 tabular-nums">{f.pred_qwen}</td>
              <td className="whitespace-nowrap px-2 py-2 tabular-nums">
                {f.train.toLocaleString()} / {f.dev} / {f.test}
              </td>
              <td className="whitespace-nowrap px-2 py-2 tabular-nums">{f.majority < 1 ? "<1" : f.majority}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function IfcFamiliesTable({ families }: { families: IfcFamily[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] border-collapse text-[12.5px]">
        <thead>
          <tr className="border-b border-border text-left text-muted">
            {["Family", "Question", "Answer", "Traps it carries", "Tasks train/dev/test"].map((h) => (
              <th key={h} className="px-2 py-1.5 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {families.map((f) => (
            <tr key={f.code} className="border-b border-border">
              <td className="px-2 py-1.5 font-semibold">{f.code}</td>
              <td className="px-2 py-1.5">{f.question}</td>
              <td className="px-2 py-1.5 text-muted">{f.answer}</td>
              <td className="px-2 py-1.5 text-muted">{f.traps}</td>
              <td className="px-2 py-1.5 tabular-nums">{f.split}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
