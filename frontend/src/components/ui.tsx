import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "danger" | "ghost";

const styles: Record<Variant, string> = {
  primary: "bg-brand-600 text-white hover:bg-brand-700 disabled:bg-slate-400",
  secondary: "bg-white text-brand-700 border-2 border-brand-500 hover:bg-brand-100 disabled:opacity-50",
  danger: "bg-white text-red-700 border-2 border-red-300 hover:bg-red-50",
  ghost: "text-brand-700 hover:bg-brand-100",
};

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      className={`min-h-12 rounded-xl px-5 py-2 font-semibold transition-colors disabled:cursor-not-allowed ${styles[variant]} ${className}`}
      {...props}
    />
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-2xl bg-white p-4 shadow-sm sm:p-6 ${className}`}>{children}</div>;
}

export function ProgressBar({ value, label }: { value: number; label?: string }) {
  return (
    <div className="w-full" role="progressbar" aria-valuenow={Math.round(value)} aria-valuemin={0} aria-valuemax={100}>
      <div className="h-4 w-full overflow-hidden rounded-full bg-brand-100">
        <div className="h-full rounded-full bg-saffron-500 transition-all" style={{ width: `${value}%` }} />
      </div>
      {label && (
        <p className="mt-1 text-sm text-slate-600">
          {label} · {Math.round(value)}%
        </p>
      )}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="rounded-xl border-2 border-red-200 bg-red-50 p-4 text-red-800" role="alert">
      <p>{message}</p>
      {onRetry && (
        <Button variant="danger" className="mt-3" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

/** Always shown on transcriptions. */
export function DraftBadge() {
  return (
    <p className="rounded-lg bg-amber-100 px-3 py-2 text-sm font-medium text-amber-900">
      ⚠️ Auto draft: please check by ear.
    </p>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="mb-1 block font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-sm text-slate-500">{hint}</span>}
    </label>
  );
}

export const selectCls = "min-h-12 w-full rounded-xl border-2 border-brand-100 bg-white px-3";
