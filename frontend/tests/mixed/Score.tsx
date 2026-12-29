import { useEffect, useState } from "react";

export function Score() {
  const [value, setValue] = useState<number | null | undefined>();
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch("/api/score", { signal: controller.signal });
        const type = response.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
        if (response.status !== 200 || type !== "application/json") throw new Error();
        const score: unknown = await response.json();
        if (typeof score !== "number" || !Number.isSafeInteger(score) || score < 0) {
          throw new Error();
        }
        if (!controller.signal.aborted) setValue(score);
      } catch {
        if (!controller.signal.aborted) setValue(null);
      }
    }
    void load();
    return () => controller.abort();
  }, []);
  return <output aria-busy={value === undefined}>{value ?? "Unavailable"}</output>;
}
