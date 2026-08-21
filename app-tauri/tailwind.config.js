/** Bảng màu và cấu hình Tailwind cho app che dòng PDF. */
module.exports = {
  content: ["./src/**/*.{html,js}"],
  darkMode: "class",
  theme: {
    extend: {
      fontFamily: {
        sans: ['Segoe UI', 'Inter', 'system-ui', 'sans-serif'],
      },
      colors: {
        // Đặt qua biến CSS để đổi nền sáng/tối chỉ bằng một class trên <html>
        canvas:  "rgb(var(--c-canvas) / <alpha-value>)",
        surface: "rgb(var(--c-surface) / <alpha-value>)",
        sidebar: "rgb(var(--c-sidebar) / <alpha-value>)",
        rail:    "rgb(var(--c-rail) / <alpha-value>)",
        line:    "rgb(var(--c-line) / <alpha-value>)",
        hover:   "rgb(var(--c-hover) / <alpha-value>)",
        ink:     "rgb(var(--c-ink) / <alpha-value>)",
        muted:   "rgb(var(--c-muted) / <alpha-value>)",
        brand:   { DEFAULT: "rgb(var(--c-brand) / <alpha-value>)",
                   600: "rgb(var(--c-brand-600) / <alpha-value>)" },
        warn:    "rgb(var(--c-warn) / <alpha-value>)",
        ok:      "rgb(var(--c-ok) / <alpha-value>)",
      },
      keyframes: {
        slide: { "0%": { transform: "translateX(-100%)" },
                 "100%": { transform: "translateX(300%)" } },
      },
      animation: { slide: "slide 1.1s ease-in-out infinite" },
    },
  },
};
