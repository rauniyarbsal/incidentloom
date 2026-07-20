import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        border: "hsl(var(--border))",
        subtle: "hsl(var(--border-subtle))",
        muted: "hsl(var(--muted))",
        "muted-foreground": "hsl(var(--muted-foreground))",
        secondary: "hsl(var(--text-secondary))",
        card: "hsl(var(--surface))",
        surface: "hsl(var(--surface))",
        "surface-elevated": "hsl(var(--surface-elevated))",
        "surface-inset": "hsl(var(--surface-inset))",
        "surface-interactive": "hsl(var(--surface-interactive))",
        primary: "hsl(var(--primary))",
        "primary-hover": "hsl(var(--primary-hover))",
        "primary-foreground": "hsl(var(--primary-foreground))",
        focus: "hsl(var(--focus))",
        success: "hsl(var(--success))",
        "success-surface": "hsl(var(--success-surface))",
        warning: "hsl(var(--warning))",
        "warning-surface": "hsl(var(--warning-surface))",
        danger: "hsl(var(--danger))",
        "danger-surface": "hsl(var(--danger-surface))",
        information: "hsl(var(--information))",
        "information-surface": "hsl(var(--information-surface))",
        "brand-panel": "hsl(var(--brand-panel))",
        "brand-panel-foreground": "hsl(var(--brand-panel-foreground))",
        "brand-panel-muted": "hsl(var(--brand-panel-muted))",
      },
      boxShadow: {
        surface: "var(--shadow-surface)",
        elevated: "var(--shadow-elevated)",
      },
      borderRadius: {
        sm: "var(--radius-sm)",
        md: "var(--radius-md)",
        lg: "var(--radius-lg)",
        xl: "var(--radius-xl)",
      },
      fontFamily: {
        sans: ["var(--font-inter)", "ui-sans-serif", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
export default config;
