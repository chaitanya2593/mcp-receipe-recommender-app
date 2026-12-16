// Blue palette for the app. Change colours here; styles.css reads them as CSS variables.
export const theme = {
  gradient: "linear-gradient(135deg, #0B2A5B 0%, #1E4FB8 50%, #3B8BEB 100%)",
  primary: "#1E4FB8",
  primaryDark: "#0B2A5B",
  primaryLight: "#3B8BEB",
  accent: "#7CC4FF",
  cardBg: "rgba(255, 255, 255, 0.96)",
  userBubble: "linear-gradient(135deg, #1E4FB8 0%, #3B8BEB 100%)",
  textPrimary: "#0F1E3A",
  textMuted: "#5B6B85",
  border: "#D6E2F5",
} as const;

export function applyTheme(): void {
  const root = document.documentElement;
  for (const [key, value] of Object.entries(theme)) {
    root.style.setProperty(`--${key}`, value);
  }
}
