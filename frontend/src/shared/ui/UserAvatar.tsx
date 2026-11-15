import { useState } from "react";

import { cn } from "@/shared/lib/cn";

export function nameInitials(name: string | undefined | null): string {
  if (!name) return "?";
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const first = parts[0]?.[0] ?? "";
  const last = parts.length > 1 ? parts[parts.length - 1][0] : "";
  return (first + last).toUpperCase() || "?";
}

/** Profile photo with an initials fallback (also used when the image fails to load). */
export function UserAvatar({
  name,
  url,
  size = 36,
  className,
}: {
  name?: string | null;
  url?: string | null;
  size?: number;
  className?: string;
}) {
  const [failed, setFailed] = useState<string | null>(null);
  const showImage = Boolean(url) && failed !== url;
  return (
    <span
      className={cn(
        "relative inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full bg-[image:var(--accent-gradient)] font-semibold text-white shadow-[0_0_0_2px_var(--bg-surface)]",
        className,
      )}
      style={{ width: size, height: size, fontSize: size * 0.36 }}
    >
      {showImage ? (
        <img
          src={url ?? undefined}
          alt=""
          loading="lazy"
          className="h-full w-full object-cover"
          onError={() => setFailed(url ?? null)}
        />
      ) : (
        <span aria-hidden="true">{nameInitials(name)}</span>
      )}
    </span>
  );
}
