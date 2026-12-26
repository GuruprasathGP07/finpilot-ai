import { useEffect, useState } from "react";
import { formatINR } from "../../lib/format";

interface CountUpAmountProps {
  value: number;
  className?: string;
}

/** Smoothly counts up to an INR figure; renders immediately when prefers-reduced-motion is set. */
export function CountUpAmount({ value, className = "" }: CountUpAmountProps) {
  const [display, setDisplay] = useState<number>(value);

  useEffect(() => {
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

    if (prefersReduced || value <= 0) {
      setDisplay(value);
      return;
    }

    const durationMs = 360;
    const start = performance.now();
    let rafId = 0;

    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / durationMs);
      const eased = 1 - Math.pow(1 - progress, 3);
      setDisplay(value * eased);
      if (progress < 1) {
        rafId = requestAnimationFrame(tick);
      } else {
        setDisplay(value);
      }
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [value]);

  return <span className={`num-tabular ${className}`}>{formatINR(display)}</span>;
}
