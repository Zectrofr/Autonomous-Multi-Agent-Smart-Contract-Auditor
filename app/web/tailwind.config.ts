import type { Config } from "tailwindcss";
import animate from "tailwindcss-animate";

const v = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    container: { center: true, padding: "2rem" },
    extend: {
      colors: {
        bg: v("bg"),
        surface: { DEFAULT: v("surface"), 2: v("surface-2"), 3: v("surface-3") },
        border: { DEFAULT: v("border"), strong: v("border-strong") },
        fg: { DEFAULT: v("fg"), muted: v("fg-muted"), subtle: v("fg-subtle") },
        accent: { DEFAULT: v("accent"), strong: v("accent-strong"), fg: v("accent-fg"), soft: v("accent-soft") },
        unknown: { DEFAULT: v("unknown"), fg: v("unknown-fg"), soft: v("unknown-soft") },
        // shadcn aliases, so generated primitives keep working unchanged
        background: v("bg"),
        foreground: v("fg"),
        card: { DEFAULT: v("surface"), foreground: v("fg") },
        popover: { DEFAULT: v("surface-2"), foreground: v("fg") },
        primary: { DEFAULT: v("accent"), foreground: v("accent-fg") },
        secondary: { DEFAULT: v("surface-2"), foreground: v("fg") },
        muted: { DEFAULT: v("surface-2"), foreground: v("fg-muted") },
        destructive: { DEFAULT: v("unknown"), foreground: v("accent-fg") },
        input: v("border"),
        ring: v("accent"),
      },
      fontFamily: {
        sans: ["Inter Variable", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Consolas", "monospace"],
      },
      fontSize: {
        xs: ["calc(13px + var(--fs-bump))", { lineHeight: "calc(18px + var(--fs-bump))" }],
        sm: ["calc(14px + var(--fs-bump))", { lineHeight: "calc(20px + var(--fs-bump))" }],
        base: ["calc(15px + var(--fs-bump))", { lineHeight: "calc(24px + var(--fs-bump))" }],
        lg: ["calc(17px + var(--fs-bump))", { lineHeight: "calc(26px + var(--fs-bump))" }],
        xl: ["calc(20px + var(--fs-bump))", { lineHeight: "calc(28px + var(--fs-bump))" }],
        "2xl": ["calc(24px + var(--fs-bump))", { lineHeight: "calc(32px + var(--fs-bump))" }],
        title: ["calc(30px + var(--fs-bump))", { lineHeight: "calc(38px + var(--fs-bump))", letterSpacing: "-0.015em", fontWeight: "650" }],
        kpi: ["calc(36px + var(--fs-bump))", { lineHeight: "calc(44px + var(--fs-bump))", letterSpacing: "-0.02em", fontWeight: "650" }],
      },
      borderRadius: {
        card: "12px",
        lg: "12px",
        md: "8px",
        sm: "6px",
      },
      boxShadow: {
        card: "0 1px 0 0 rgb(255 255 255 / 0.03) inset, 0 8px 24px -12px rgb(0 0 0 / 0.6)",
        glow: "0 0 0 1px rgb(var(--accent) / 0.35), 0 0 24px -4px rgb(var(--accent) / 0.35)",
      },
      spacing: { sidebar: "248px" },
      keyframes: {
        "accordion-down": { from: { height: "0" }, to: { height: "var(--radix-accordion-content-height)" } },
        "accordion-up": { from: { height: "var(--radix-accordion-content-height)" }, to: { height: "0" } },
        shimmer: { "100%": { transform: "translateX(100%)" } },
      },
      animation: {
        shimmer: "shimmer 1.6s infinite",
      },
    },
  },
  plugins: [animate],
} satisfies Config;
