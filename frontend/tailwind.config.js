const colors = require("tailwindcss/colors");

// Colours that dark mode changes. Each keeps Tailwind's own value unless the variable
// `--{use}-{colour}-{shade}` is set, and only src/styles/dark.css sets them. The use (text,
// bg, border) is part of the name because one shade serves differently in each: gray-800 is
// the page's text and a button's background.
const channels = (hex) =>
  (hex.length === 4 ? hex.replace(/[0-9a-f]/gi, "$&$&") : hex)
    .match(/[0-9a-f]{2}/gi)
    .map((x) => parseInt(x, 16))
    .join(" ");
const themed = (use, shades) =>
  Object.fromEntries(
    Object.entries(shades).map(([name, list]) => [
      name,
      list === true
        ? `rgb(var(--${use}-${name}, ${channels(colors[name])}) / <alpha-value>)`
        : Object.fromEntries(
            list.map((shade) => [
              shade,
              `rgb(var(--${use}-${name}-${shade}, ${channels(colors[name][shade])}) / <alpha-value>)`,
            ])
          ),
    ])
  );

/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontSize: {
        xxs: ".625rem",
      },
      colors: {
        inputBlue: "#2684FF",
        gradientBlue: "var(--gradient-blue)",
        gradientRed: "var(--gradient-red)",
      },
      textColor: themed("text", {
        gray: [400, 500, 600, 700, 800],
        blue: [500, 600, 700, 800],
        green: [800],
        red: [500, 700],
        yellow: [600, 800, 900],
        orange: [800, 900],
        amber: [800],
      }),
      backgroundColor: themed("bg", {
        white: true,
        gray: [50, 100, 200, 300, 700, 800],
        blue: [50, 100, 200, 800],
        green: [50, 100, 200],
        red: [100, 200],
        yellow: [50, 200],
        orange: [50],
      }),
      borderColor: {
        DEFAULT: `rgb(var(--border-gray-200, ${channels(colors.gray[200])}) / <alpha-value>)`,
        ...themed("border", {
          white: true,
          gray: [100, 200, 300, 400, 800],
          blue: [200],
          orange: [200],
          yellow: [500],
        }),
      },
      width: {
        "1/9": "11.11111111111111%",
        "2/9": "22.22222222222222%",
        "1/14": "7.142857142857143%",
        "1/7": "14.285714285714286%",
        "3/14": "21.428571428571427%",
        "2/7": "28.57142857142857%",
        "5/14": "35.714285714285715%",
        "3/7": "42.857142857142854%",
      },
    },
  },
  plugins: [require("daisyui"), require("@tailwindcss/typography")],
  daisyui: { themes: false },
};
