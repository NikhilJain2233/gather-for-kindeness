/** Small building blocks shared by every page, so the pages stay easy to read. */
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** White rounded container used for almost every section. */
export function Panel({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <section className={cn("rounded-2xl border bg-card p-5 shadow-card sm:p-6", className)}>
      {children}
    </section>
  );
}

const CHIP_TONES = {
  mint: "bg-secondary text-secondary-foreground",
  ember: "bg-ember-soft text-ember-soft-foreground",
  info: "bg-info-soft text-info",
  coral: "bg-coral-soft text-coral",
  muted: "bg-muted text-muted-foreground",
  solid: "bg-primary text-primary-foreground",
} as const;

export type ChipTone = keyof typeof CHIP_TONES;

export function Chip({
  tone = "mint",
  className,
  children,
}: {
  tone?: ChipTone;
  className?: string;
  children: ReactNode;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold whitespace-nowrap [&_svg]:size-3.5",
        CHIP_TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

/** Progress bar. `value` is between 0 and 1. */
export function Meter({
  value,
  label,
  tone = "primary",
  className,
}: {
  value: number;
  label: string;
  tone?: "primary" | "ember";
  className?: string;
}) {
  const percent = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
      className={cn("h-2.5 w-full overflow-hidden rounded-full bg-muted", className)}
    >
      <div
        className={cn(
          "h-full rounded-full transition-[width] duration-700",
          tone === "ember" ? "bg-ember-gradient" : "bg-brand-gradient",
        )}
        style={{ width: `${percent}%` }}
      />
    </div>
  );
}

export function StatTile({
  value,
  label,
  className,
}: {
  value: ReactNode;
  label: string;
  className?: string;
}) {
  return (
    <div className={cn("rounded-xl border bg-background/60 px-3 py-3 text-center", className)}>
      <div className="font-display text-2xl font-extrabold leading-tight">{value}</div>
      <div className="mt-0.5 text-xs text-muted-foreground">{label}</div>
    </div>
  );
}

const AVATAR_TINTS = [
  "bg-secondary text-secondary-foreground",
  "bg-info-soft text-info",
  "bg-ember-soft text-ember-soft-foreground",
  "bg-coral-soft text-coral",
] as const;

/** Round avatar showing a person's initials, tinted consistently per name. */
export function Avatar({
  name,
  size = "md",
  className,
}: {
  name: string;
  size?: "sm" | "md" | "lg" | "xl";
  className?: string;
}) {
  const sizes = {
    sm: "size-8 text-xs",
    md: "size-10 text-sm",
    lg: "size-14 text-lg",
    xl: "size-20 text-2xl",
  } as const;
  const initials = name
    .replace(/\(.*\)/, "")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0] ?? "")
    .join("")
    .toUpperCase();
  let hash = 0;
  for (const char of name) hash = (hash + char.charCodeAt(0)) % AVATAR_TINTS.length;
  return (
    <span
      aria-hidden="true"
      className={cn(
        "inline-grid shrink-0 place-items-center rounded-full font-semibold",
        AVATAR_TINTS[hash] ?? AVATAR_TINTS[0],
        sizes[size],
        className,
      )}
    >
      {initials}
    </span>
  );
}

/** Title block at the top of each page. */
export function PageHeader({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <header className="mb-6 flex flex-col gap-4 sm:mb-8 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow ? (
          <p className="mb-1.5 text-xs font-bold tracking-[0.14em] text-primary uppercase">
            {eyebrow}
          </p>
        ) : null}
        <h1 className="text-3xl font-extrabold sm:text-4xl">{title}</h1>
        <p className="mt-2 max-w-2xl text-muted-foreground">{description}</p>
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </header>
  );
}

/** Heading row inside a panel, with an optional link or note on the right. */
export function SectionTitle({ title, aside }: { title: string; aside?: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <h3 className="text-lg font-bold">{title}</h3>
      {aside ? <div className="shrink-0 text-sm text-muted-foreground">{aside}</div> : null}
    </div>
  );
}

/** − value + control used for counting blankets and jackets. */
export function Stepper({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number;
  onChange: (delta: number) => void;
}) {
  const button =
    "grid size-10 place-items-center rounded-xl border bg-card text-lg font-bold transition-colors hover:bg-accent focus-visible:outline-hidden focus-visible:ring-3 focus-visible:ring-ring cursor-pointer";
  return (
    <div className="flex items-center gap-3">
      <button
        type="button"
        className={button}
        aria-label={`Fewer ${label}`}
        onClick={() => onChange(-1)}
      >
        −
      </button>
      <b className="w-8 text-center font-display text-xl tabular-nums" aria-live="polite">
        {value}
      </b>
      <button
        type="button"
        className={button}
        aria-label={`More ${label}`}
        onClick={() => onChange(1)}
      >
        +
      </button>
    </div>
  );
}
