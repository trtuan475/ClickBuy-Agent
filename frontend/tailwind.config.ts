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
        nav: "var(--nav)",
        top: "var(--top)",
        primary: { DEFAULT: "var(--primary)", hover: "var(--primary-hover)" },
        danger: "var(--danger)",
        ok: { DEFAULT: "var(--ok)", bg: "var(--ok-bg)" },
      },
      fontFamily: { sans: ["var(--font-sans)", "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
} satisfies Config;
