"use client";

import { useState } from "react";
import {
  DEFAULT_MAX_SCALE,
  DEFAULT_MIN_SCALE,
  DEFAULT_PRESETS,
  clampScale,
} from "@/lib/pricing";
import styles from "./ScaleSelect.module.css";

type Props = {
  value: number;
  onChange: (scale: number) => void;
  presets?: number[];
  minScale?: number;
  maxScale?: number;
  configScale?: number;
};

export function ScaleSelect({
  value,
  onChange,
  presets = DEFAULT_PRESETS,
  minScale = DEFAULT_MIN_SCALE,
  maxScale = DEFAULT_MAX_SCALE,
  configScale,
}: Props) {
  const isPreset = presets.some((p) => p === value);
  const [customMode, setCustomMode] = useState(!isPreset);
  const [customText, setCustomText] = useState(String(value));

  const apply = (n: number) => {
    const next = clampScale(n, minScale, maxScale);
    onChange(next);
    if (presets.includes(next)) {
      setCustomMode(false);
    } else {
      setCustomMode(true);
      setCustomText(String(next));
    }
  };

  return (
    <span className={styles.wrap}>
      <label className={styles.label} htmlFor="vss-scale">
        倍率
      </label>
      <select
        id="vss-scale"
        className={styles.select}
        value={customMode || !isPreset ? "custom" : String(value)}
        onChange={(e) => {
          const v = e.target.value;
          if (v === "custom") {
            setCustomMode(true);
            setCustomText(String(value));
            return;
          }
          apply(Number(v));
        }}
        title={`score × 倍率 → 买价；服务端配置默认 ×${configScale ?? "—"}`}
      >
        {presets.map((p) => (
          <option key={p} value={p}>
            ×{p}
          </option>
        ))}
        <option value="custom">自定义…</option>
      </select>
      {customMode || !isPreset ? (
        <input
          className={styles.input}
          type="number"
          min={minScale}
          max={maxScale}
          step={1}
          value={customText}
          onChange={(e) => setCustomText(e.target.value)}
          onBlur={() => {
            const n = Number(customText);
            if (Number.isFinite(n)) apply(n);
            else setCustomText(String(value));
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              (e.target as HTMLInputElement).blur();
            }
          }}
          aria-label="自定义倍率"
        />
      ) : null}
      <span className={styles.hint}>
        {minScale}–{maxScale}
      </span>
    </span>
  );
}
