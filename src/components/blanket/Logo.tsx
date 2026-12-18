import { cn } from "@/lib/utils";

/** Brand mark: a folded blanket with a heart. Same artwork as public/favicon.svg. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={cn("size-9", className)} aria-hidden="true">
      <rect width="64" height="64" rx="16" className="fill-primary" />
      <rect
        x="16"
        y="16"
        width="32"
        height="32"
        rx="6"
        fill="none"
        stroke="white"
        strokeWidth="4"
      />
      <path d="M16 30h32M16 38h32" stroke="white" strokeWidth="4" />
      <path
        d="M32 44.500l-6.200-6c-2.300-2.300-.7-6.200 2.500-6.200 1.500 0 2.800.8 3.700 2 .9-1.200 2.200-2 3.700-2 3.200 0 4.800 3.900 2.500 6.200z"
        className="fill-ember stroke-primary"
        strokeWidth="2"
      />
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark />
      <span className="font-display text-lg font-extrabold tracking-tight">Blanket Run</span>
    </span>
  );
}
