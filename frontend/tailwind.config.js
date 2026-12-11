/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  corePlugins: {
    preflight: false,
  },
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#eff6ff",
          500: "#165dff",
          600: "#0e42d2",
        },
      },
    },
  },
  plugins: [],
};
