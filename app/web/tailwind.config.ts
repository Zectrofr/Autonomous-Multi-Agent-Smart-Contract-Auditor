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
        xs: ["13px", { lineHeight: "18px" }],
        sm: ["14px", { lineHeight: "20px" }],
        base: ["15px", { lineHeight: "24px" }],
        lg: ["17px", { lineHeight: "26px" }],
        xl: ["20px", { lineHeight: "28px" }],
        "2xl": ["24px", { lineHeight: "32px" }],
        title: ["30px", { lineHeight: "38px", letterSpacing: "-0.015em", fontWeight: "650" }],
        kpi: ["36px", { lineHeight: "44px", letterSpacing: "-0.02em", fontWeight: "650" }],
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
