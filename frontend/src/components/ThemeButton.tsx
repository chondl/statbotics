import React from "react";
import { BsMoon, BsSun } from "react-icons/bs";

const KEY = "theme";

// In the page's head: the visitor's choice of dark mode, set before the first paint.
export const THEME_SCRIPT = `try{if(localStorage.getItem("${KEY}")==="dark")document.documentElement.classList.add("dark")}catch(e){}`;

function switchTheme() {
  const dark = document.documentElement.classList.toggle("dark");
  try {
    localStorage.setItem(KEY, dark ? "dark" : "light");
  } catch {
    // A browser that keeps nothing: the choice holds until the page is loaded again.
  }
}

// Both icons are drawn and src/styles/dark.css shows one, so the exported page is the same
// in either mode.
export default function ThemeButton() {
  return (
    <button
      type="button"
      onClick={switchTheme}
      className="w-8 md:max-[959px]:w-7 h-10 flex-none inline-flex items-center justify-center text-lg text-gray-300 hover:text-gray-100"
      aria-label="Switch between light and dark mode"
      title="Switch between light and dark mode"
    >
      <BsMoon className="theme-moon" />
      <BsSun className="theme-sun" />
    </button>
  );
}
