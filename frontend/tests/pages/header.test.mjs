// The site's header at each width it is drawn at: whether it fits depends on the export's
// styles, the fonts and the search box as a real browser lays them out, which no test of
// the component's code can measure.
import assert from "node:assert/strict";
import { test } from "node:test";

import { T0 } from "./makeFixtures.mjs";
import { suite } from "./suite.mjs";

const S = await suite();
const at = (width) => ({ context: { viewport: { width, height: 900 } } });
// The least space between two neighbouring header items that still reads as two.
const MIN_GAP_PX = 4;
// The search box's narrowest own width (Tailwind's w-40, in the narrow range).
const SEARCH_MIN_PX = 160;

// The header row's drawn items, left to right: each link (or the logo with its name), the
// Misc menu's label, the dots menu's icon and the search box, by the box of what is drawn.
const headerItems = () => {
  const row = document.querySelector("div.sticky");
  const shown = (el) => el.getBoundingClientRect().width > 0;
  const items = [];
  for (const child of row.children) {
    if (!shown(child)) continue;
    // The menus' lists (Misc's, the dots menu's) are drawn only on hover: never measured.
    const search = child.querySelector("[class*='control']");
    const drawn =
      child.tagName === "A"
        ? child
        : (search ?? child.querySelector(":scope > a, :scope > div > p, :scope > svg"));
    if (!drawn || !shown(drawn)) continue;
    const r = drawn.getBoundingClientRect();
    const name = search ? "search" : drawn.textContent.trim() || "dots menu";
    items.push({ name, left: r.left, right: r.right });
  }
  const doc = document.documentElement;
  return {
    items,
    scrollWidth: doc.scrollWidth,
    clientWidth: doc.clientWidth,
  };
};

test("header: fits the window at every width the computer header is drawn at", async () => {
  const problems = [];
  S.data.use("A");
  // 768 is where the computer header replaces the phone menu; 959 and 960 are either side
  // of where its narrow spacing ends.
  for (const width of [768, 800, 859, 959, 960, 1024, 1280]) {
    const pg = await S.open(at(width));
    try {
      // The Teams page, whose width is the header's (the home page's intro box has its
      // own width at 768 px).
      await pg.load("/teams", { clock: T0 });
      const { items, scrollWidth, clientWidth } = await pg.page.evaluate(headerItems);
      const names = items.map((it) => it.name);
      const wanted = ["Statbotics", "Teams", "Events", "Matches", "Records", "Misc", "API", "Blog"];
      for (const want of wanted)
        if (!names.includes(want)) problems.push(`${width} px: ${want} is not in the header`);
      const search = items.find((it) => it.name === "search");
      if (!search) problems.push(`${width} px: the search box is not drawn`);
      // The box is squeezed when the row runs out of room: it keeps its own width.
      else if (search.right - search.left < SEARCH_MIN_PX)
        problems.push(`${width} px: the search box squeezed to ${(search.right - search.left).toFixed(1)} px`);
      if (scrollWidth !== clientWidth)
        problems.push(`${width} px: the page scrolls sideways (${scrollWidth} in ${clientWidth})`);
      for (const it of items)
        if (it.left < 0 || it.right > clientWidth)
          problems.push(
            `${width} px: ${it.name} from ${it.left.toFixed(1)} to ${it.right.toFixed(1)}, outside the window`
          );
      for (let i = 1; i < items.length; i++) {
        const gap = items[i].left - items[i - 1].right;
        if (gap < MIN_GAP_PX)
          problems.push(
            `${width} px: ${items[i - 1].name} and ${items[i].name} ${gap.toFixed(1)} px apart`
          );
      }
    } finally {
      await pg.close();
    }
  }
  assert.deepEqual(problems, []);
});

test("header: the phone menu lists every page, Records after Matches", async () => {
  S.data.use("A");
  const pg = await S.open(at(390));
  try {
    await pg.load("/", { clock: T0 });
    await pg.page.locator("div.sticky button.outline-none").click();
    const links = await pg.page.$$eval("div.sticky + div > a", (as) =>
      as.filter((a) => a.getBoundingClientRect().height > 0).map((a) => a.textContent.trim())
    );
    assert.deepEqual(links, ["Teams", "Events", "Matches", "Records", "API", "Blog"]);
  } finally {
    await pg.close();
  }
});

// Only a browser shows that the stylesheet follows the button, and that the choice is in
// force again at the next load.
test("header: the button turns dark mode on, a reload keeps it, and it turns off again", async () => {
  S.data.use("A");
  const pg = await S.open(at(390));
  const ground = () =>
    pg.page.evaluate(() => getComputedStyle(document.querySelector("#__next .min-h-screen")).backgroundColor);
  const button = pg.page.getByRole("button", { name: "Switch between light and dark mode" });
  try {
    await pg.load("/teams", { clock: T0 });
    assert.equal(await ground(), "rgb(255, 255, 255)");
    await button.click();
    const dark = await ground();
    assert.notEqual(dark, "rgb(255, 255, 255)");
    await pg.load("/teams", { how: "reload" });
    assert.equal(await ground(), dark);
    // A browser that refuses to keep the choice still switches.
    await pg.page.evaluate(() => {
      Storage.prototype.setItem = () => {
        throw new Error("blocked");
      };
    });
    await button.click();
    assert.equal(await ground(), "rgb(255, 255, 255)");
  } finally {
    await pg.close();
  }
});
