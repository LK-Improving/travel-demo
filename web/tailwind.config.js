/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        "cream-canvas": "#FAF9F6",
        "desktop-backdrop": "#F2F0EB",
        "pure-white": "#FFFFFF",
        "warm-border": "#ECEAE4",
        "warm-bubble": "#F0EFEA",
        "warm-tint": "#F4F3EE",
        charcoal: "#18181B",
        "warm-gray": "#71717A",
        "warm-gray-light": "#A1A1AA",
        "forest-green": "#1E4D40",
        "forest-tint": "#F2F6F4",
      },
      fontFamily: {
        editorial: ['"Noto Serif SC"', '"Playfair Display"', "Georgia", "serif"],
        "sans-ui": [
          '"Noto Sans SC"',
          '"Inter"',
          "-apple-system",
          "BlinkMacSystemFont",
          "sans-serif",
        ],
        "mono-num": ['"JetBrains Mono"', "ui-monospace", "SFMono-Regular", "monospace"],
      },
      fontSize: {
        "hero-serif": [
          "28px",
          { lineHeight: "38px", letterSpacing: "-0.02em", fontWeight: "600" },
        ],
        "editorial-lg": [
          "22px",
          { lineHeight: "30px", letterSpacing: "-0.02em", fontWeight: "600" },
        ],
        "brand-md": [
          "17px",
          { lineHeight: "24px", letterSpacing: "-0.01em", fontWeight: "600" },
        ],
        "item-title": [
          "15px",
          { lineHeight: "22px", letterSpacing: "-0.01em", fontWeight: "600" },
        ],
        "body-copy": ["14px", { lineHeight: "22px", fontWeight: "400" }],
        "meta-sm": ["12px", { lineHeight: "18px", fontWeight: "400" }],
        "mono-time": ["12px", { lineHeight: "18px", fontWeight: "500" }],
        "label-xs": ["11px", { lineHeight: "16px", fontWeight: "500" }],
      },
      spacing: {
        "page-x": "20px",
        "card-pad": "20px",
      },
      borderRadius: {
        card: "20px",
        bubble: "18px",
        prompt: "14px",
        thumb: "12px",
      },
    },
  },
  plugins: [],
};
