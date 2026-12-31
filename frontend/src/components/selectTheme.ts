import { defaultTheme } from "react-select";

// Every drop-down takes react-select's default colours, so they are named here once as
// variables. Light mode keeps the library's own values; src/styles/dark.css sets dark mode's.
for (const name of Object.keys(defaultTheme.colors) as (keyof typeof defaultTheme.colors)[]) {
  defaultTheme.colors[name] = `var(--select-${name}, ${defaultTheme.colors[name]})`;
}
