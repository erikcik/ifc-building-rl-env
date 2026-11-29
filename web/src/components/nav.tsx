"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Overview" },
  { href: "/tasks", label: "Task explorer" },
  { href: "/training", label: "Training" },
];

export function Nav() {
  const path = usePathname();
  return (
    <nav className="border-b border-border bg-card">
      <div className="mx-auto flex max-w-[1100px] items-center gap-1 overflow-x-auto px-4 py-2 text-[13px]">
        <span className="mr-3 whitespace-nowrap font-semibold">RL environment showcase</span>
        {LINKS.map((l) => {
          const active = l.href === "/" ? path === "/" : path.startsWith(l.href);
          return (
            <Link
              key={l.href}
              href={l.href}
              className={`whitespace-nowrap rounded-md px-2.5 py-1 ${active ? "bg-foreground/[0.07] font-medium" : "text-muted hover:text-foreground"}`}
            >
              {l.label}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
