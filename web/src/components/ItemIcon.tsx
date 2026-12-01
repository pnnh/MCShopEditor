"use client";

import { useEffect, useState } from "react";
import { itemInitial, modColor } from "@/lib/placeholder";
import styles from "./ItemIcon.module.css";

type Props = {
  displayName: string;
  id: string;
  modId?: string;
  iconUrl?: string | null;
  size?: number;
};

export function ItemIcon({
  displayName,
  id,
  modId,
  iconUrl,
  size = 36,
}: Props) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [iconUrl]);

  const showImg = Boolean(iconUrl) && !failed;
  const bg = modColor(modId);
  const letter = itemInitial(displayName, id);

  return (
    <span
      className={styles.icon}
      style={{
        width: size,
        height: size,
        background: showImg ? "transparent" : bg,
        fontSize: size * 0.45,
      }}
      title={modId || id}
    >
      {showImg ? (
        // eslint-disable-next-line @next/next/no-img-element -- proxied dynamic PNGs from bridge
        <img
          className={styles.img}
          src={iconUrl!}
          alt=""
          width={size}
          height={size}
          loading="lazy"
          decoding="async"
          onError={() => setFailed(true)}
        />
      ) : (
        <span className={styles.letter} aria-hidden>
          {letter}
        </span>
      )}
    </span>
  );
}
