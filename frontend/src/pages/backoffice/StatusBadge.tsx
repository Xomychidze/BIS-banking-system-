import { cn } from "@/lib/utils";

export type KycStatus = "pending" | "approved" | "rejected";

const styles: Record<KycStatus, { label: string; className: string }> = {
  pending: {
    label: "На проверке",
    className:
      "bg-[color-mix(in_srgb,var(--color-warning)_15%,transparent)] text-[var(--color-warning)]",
  },
  approved: {
    label: "Одобрено",
    className:
      "bg-[color-mix(in_srgb,var(--color-success)_15%,transparent)] text-[var(--color-success)]",
  },
  rejected: {
    label: "Отклонено",
    className:
      "bg-[color-mix(in_srgb,var(--color-danger)_15%,transparent)] text-[var(--color-danger)]",
  },
};

export function StatusBadge({ status }: { status: KycStatus }) {
  const s = styles[status];
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium",
        s.className,
      )}
    >
      {s.label}
    </span>
  );
}