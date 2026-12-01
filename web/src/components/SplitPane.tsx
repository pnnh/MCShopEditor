"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
} from "react";
import styles from "./SplitPane.module.css";

const MIN_RATIO = 1 / 4; // 1:3 → left share = 0.25
const MAX_RATIO = 3 / 4; // 3:1 → left share = 0.75

type Props = {
  left: ReactNode;
  right: ReactNode;
};

export function SplitPane({ left, right }: Props) {
  const [leftRatio, setLeftRatio] = useState(0.5);
  const wrapRef = useRef<HTMLDivElement>(null);
  const dragging = useRef(false);

  const clamp = (r: number) => Math.min(MAX_RATIO, Math.max(MIN_RATIO, r));

  const onPointerDown = useCallback((e: ReactPointerEvent<HTMLDivElement>) => {
    dragging.current = true;
    e.currentTarget.setPointerCapture(e.pointerId);
  }, []);

  const onPointerMove = useCallback((e: ReactPointerEvent<HTMLDivElement>) => {
    if (!dragging.current || !wrapRef.current) return;
    const rect = wrapRef.current.getBoundingClientRect();
    if (rect.width <= 0) return;
    setLeftRatio(clamp((e.clientX - rect.left) / rect.width));
  }, []);

  const onPointerUp = useCallback(() => {
    dragging.current = false;
  }, []);

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") dragging.current = false;
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className={styles.wrap} ref={wrapRef}>
      <div className={styles.pane} style={{ flex: `${leftRatio} 1 0` }}>
        {left}
      </div>
      <div
        className={styles.divider}
        role="separator"
        aria-orientation="vertical"
        aria-valuemin={25}
        aria-valuemax={75}
        aria-valuenow={Math.round(leftRatio * 100)}
        tabIndex={0}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft") {
            e.preventDefault();
            setLeftRatio((r) => clamp(r - 0.02));
          } else if (e.key === "ArrowRight") {
            e.preventDefault();
            setLeftRatio((r) => clamp(r + 0.02));
          }
        }}
      />
      <div className={styles.pane} style={{ flex: `${1 - leftRatio} 1 0` }}>
        {right}
      </div>
    </div>
  );
}
