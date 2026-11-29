"use client";

import { useState } from "react";
import type { Episode, Sample } from "@/lib/types";

function Tabs<T>({ items, render }: { items: { label: string; value: T }[]; render: (v: T) => React.ReactNode }) {
  const [active, setActive] = useState(0);
  return (
    <div>
      <div role="tablist" className="mb-2.5 flex flex-wrap gap-1">
        {items.map((it, i) => (
          <button
            key={it.label}
            role="tab"
            aria-selected={i === active}
            onClick={() => setActive(i)}
            className={`cursor-pointer rounded-full border px-2.5 py-1 text-xs transition-colors ${
              i === active ? "border-primary bg-primary text-primary-foreground" : "border-border hover:border-muted"
            }`}
          >
            {it.label}
          </button>
        ))}
      </div>
      <div role="tabpanel">{items[active] ? render(items[active].value) : null}</div>
    </div>
  );
}

const card = "mb-2 rounded-[10px] border border-border bg-card px-3.5 py-3";
const code = "rounded-[5px] bg-code px-1.5 py-px font-mono text-xs";

export function SampleTasks({ samples }: { samples: Record<string, Sample[]> }) {
  const items = Object.keys(samples)
    .sort()
    .map((k) => ({ label: k, value: samples[k] }));
  return (
    <Tabs
      items={items}
      render={(list) =>
        list.map((s) => (
          <div key={s.id} className={card}>
            <div className="text-[13px] leading-relaxed">{s.q}</div>
            <div className="mt-1.5 text-[11.5px] text-muted">
              site {s.site} · answer <span className={code}>{s.a}</span>
            </div>
          </div>
        ))
      }
    />
  );
}

const tag = { call: "model runs", out: "sandbox returns", say: "model says" } as const;

export function EpisodeViewer({ episodes }: { episodes: Episode[] }) {
  return (
    <Tabs
      items={episodes.map((e) => ({ label: `${e.id} · ${e.family}`, value: e }))}
      render={(e) => (
        <div className={card}>
          <span className="float-right text-xs font-semibold text-success">
            reward {e.reward == null ? "–" : e.reward.toFixed(1)}
          </span>
          <div className="text-[13px] leading-relaxed">{e.question}</div>
          <div className="mt-1.5 text-[11.5px] text-muted">
            {e.turns} tool calls · {e.tokens.toLocaleString()} tokens · key <span className={code}>{JSON.stringify(e.key)}</span>
          </div>
          <div className="mt-2.5 flex flex-col gap-1.5">
            {e.steps.map((s, i) => (
              <div key={i} className="text-xs">
                <div className="mb-0.5 text-[10.5px] uppercase tracking-wider text-muted">{tag[s.kind]}</div>
                <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-md bg-code px-2.5 py-2 font-mono text-[11.5px] leading-snug">
                  {s.text}
                </pre>
              </div>
            ))}
          </div>
        </div>
      )}
    />
  );
}
