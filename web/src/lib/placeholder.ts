/** Deterministic hue from modId for placeholder icons. */
export function modColor(modId: string | undefined): string {
  const s = modId || "minecraft";
  let h = 0;
  for (let i = 0; i < s.length; i++) {
    h = (h * 31 + s.charCodeAt(i)) >>> 0;
  }
  const hue = h % 360;
  return `hsl(${hue} 38% 42%)`;
}

export function itemInitial(displayName: string, id: string): string {
  const name = (displayName || id || "?").trim();
  const ch = name.charAt(0);
  return ch.toUpperCase() || "?";
}
