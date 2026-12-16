// The class-list builder: a condition that is false adds nothing (it used to add the word
// "false" to the element's classes).
import assert from "node:assert/strict";
import { test } from "node:test";

import { classnames } from "../src/utils/classnames.ts";

test("classnames joins the classes given and leaves out a false, null or undefined part", () => {
  assert.equal(classnames("a", "b c"), "a b c");
  assert.equal(classnames("pt-0", false && "hidden", "md:hidden"), "pt-0 md:hidden");
  assert.equal(classnames("x", null, undefined, ""), "x");
  assert.equal(classnames("x", true && "hidden"), "x hidden");
});
