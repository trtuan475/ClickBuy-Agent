import type { Config } from "tailwindcss";

export default {
  content: ["./src/components/**/*.{ts,tsx}", "./src/app/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "var(--bg)",
        surface: "var(--surface)",
        ink: "var(--ink)",
        muted: "var(--muted)",
        subtle: "var(--subtle)",
        line: "var(--line)",
        line2: "var(--line2)",
        soft: "var(--soft)",
        soft2: "var(--soft2)",
        yellow: "var(--yellow)",
        pink: "var(--pink-soft)",
        primary: { DEFAULT: "var(--primary)", hover: "var(--primary-hover)" },
        danger: "var(--danger)",
        ok: { DEFAULT: "var(--ok)", bg: "var(--ok-bg)" },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "system-ui", "sans-serif"],
      },
      boxShadow: {
        stamp: "var(--shadow-stamp)",
        "stamp-sm": "var(--shadow-stamp-sm)",
      },
    },
  },
  plugins: [],
} satisfies Config;
