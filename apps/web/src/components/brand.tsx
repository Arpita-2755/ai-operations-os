/** Kriyora brand: logo mark (scattered points converging into one forward arrow) + wordmark. */
import clsx from "clsx";

export const PRODUCT = "Kriyora";
export const TAGLINE = "From scattered data to the right next move.";

export function LogoMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 40" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="kg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#6366f1" />
          <stop offset="1" stopColor="#06b6d4" />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="10" fill="url(#kg)" />
      <circle cx="10" cy="11" r="2.6" fill="#fff" opacity="0.75" />
      <circle cx="9" cy="28" r="2.6" fill="#fff" opacity="0.75" />
      <circle cx="17" cy="20" r="2.6" fill="#fff" opacity="0.9" />
      <path
        d="M12 12.5 L19 19 M11.5 26.5 L18.5 21"
        stroke="#fff"
        strokeWidth="1.6"
        strokeLinecap="round"
        opacity="0.8"
      />
      <path
        d="M20 20 H30 M26 15.5 L30.5 20 L26 24.5"
        stroke="#fff"
        strokeWidth="2.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      />
    </svg>
  );
}

export function Wordmark({ dark = false, size = "md" }: { dark?: boolean; size?: "md" | "lg" }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark className={size === "lg" ? "h-10 w-10" : "h-8 w-8"} />
      <span
        className={clsx(
          "font-semibold tracking-tight",
          size === "lg" ? "text-2xl" : "text-lg",
          dark ? "text-white" : "text-slate-900",
        )}
      >
        {PRODUCT}
      </span>
    </span>
  );
}
