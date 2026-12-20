import { useEffect, useState } from "react";

export function Score() {
  const [value, setValue] = useState<number | null>(null);
  useEffect(() => {
    void fetch("/api/score").then((result) => result.json()).then(setValue);
  }, []);
  return <output>{value ?? "Unavailable"}</output>;
}
