// Tests of the formatting of replies, run with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { BLOCKS, INLINES, inline, parse } from "../../lmconman/web/js/markdown.js";

const text = (value) => ({ type: "text", text: value });

// Every node of TREE, blocks and inlines, depth first.
function* nodes(tree) {
  for (const node of tree) {
    yield node;
    if (node.children) yield* nodes(node.children);
    if (node.items) for (const item of node.items) yield* nodes(item);
    if (node.head) for (const cell of node.head) yield* nodes(cell);
    if (node.rows) for (const row of node.rows) for (const cell of row) yield* nodes(cell);
  }
}

test("paragraphs are split by blank lines, and a line break within one is kept", () => {
  assert.deepEqual(parse("One\ntwo\n\nThree"), [
    { type: "paragraph", children: [text("One"), { type: "break" }, text("two")] },
    { type: "paragraph", children: [text("Three")] },
  ]);
});

test("headings take one to six #, and a # without a space is text", () => {
  assert.deepEqual(parse("# One\n### Three ###\n#hashtag\n####### seven"), [
    { type: "heading", level: 1, children: [text("One")] },
    { type: "heading", level: 3, children: [text("Three")] },
    { type: "paragraph", children: [text("#hashtag"), { type: "break" }, text("####### seven")] },
  ]);
});

test("a code block keeps its text as it is, and one left open runs to the end", () => {
  assert.deepEqual(parse("```python\nprint(\"**not bold**\")\n  x = 1\n```\nafter"), [
    { type: "code", lang: "python", text: "print(\"**not bold**\")\n  x = 1" },
    { type: "paragraph", children: [text("after")] },
  ]);
  assert.deepEqual(parse("Here:\n~~~\n<b>still code"), [
    { type: "paragraph", children: [text("Here:")] },
    { type: "code", lang: "", text: "<b>still code" },
  ]);
});

test("lists, ordered from their first number, and nested by indentation", () => {
  const [list] = parse("3. three\n4. four\n   - inner\n   - more\n5. five");
  assert.equal(list.type, "list");
  assert.equal(list.ordered, true);
  assert.equal(list.start, 3);
  assert.equal(list.items.length, 3);
  assert.deepEqual(list.items[0], [{ type: "paragraph", children: [text("three")] }]);
  assert.equal(list.items[1][1].type, "list");
  assert.equal(list.items[1][1].ordered, false);
  assert.equal(list.items[1][1].items.length, 2);
  assert.deepEqual(parse("Steps:\n- one\n- two").map((block) => block.type), ["paragraph", "list"]);
  assert.deepEqual(parse("- a\n\n- b")[0].items.length, 2);
  assert.deepEqual(parse("- a\n1. b").map((block) => block.type), ["list", "list"]);
});

test("a table takes its alignment from the row of dashes", () => {
  assert.deepEqual(parse("| Name | Size |\n|:-----|-----:|\n| a \\| b | **1** |\n| c"), [{
    type: "table", align: ["left", "right"],
    head: [[text("Name")], [text("Size")]],
    rows: [[[text("a | b")], [{ type: "strong", children: [text("1")] }]], [[text("c")], []]],
  }]);
  assert.equal(parse("| a | b |\n| --- |")[0].type, "paragraph");
});

test("bold, italic, both, and code within a line", () => {
  assert.deepEqual(inline("**bold** and *it* and ***both*** and `x * y`"), [
    { type: "strong", children: [text("bold")] }, text(" and "),
    { type: "em", children: [text("it")] }, text(" and "),
    { type: "strong", children: [{ type: "em", children: [text("both")] }] }, text(" and "),
    { type: "code", text: "x * y" },
  ]);
  assert.deepEqual(inline("**bold *it* bold**"), [
    { type: "strong", children: [text("bold "), { type: "em", children: [text("it")] }, text(" bold")] },
  ]);
  assert.deepEqual(inline("__under__ and _score_"), [
    { type: "strong", children: [text("under")] }, text(" and "), { type: "em", children: [text("score")] },
  ]);
});

test("a * or _ that opens nothing is text", () => {
  assert.deepEqual(inline("2 * 3 * 4"), [text("2 * 3 * 4")]);
  assert.deepEqual(inline("snake_case_name"), [text("snake_case_name")]);
  for (const one of ["a * b*", "*a *", "a_b_", "_a_b"]) assert.deepEqual(inline(one), [text(one)], one);
  assert.deepEqual(inline("**not closed"), [text("**not closed")]);
  assert.deepEqual(inline("\\*escaped\\* and \\`tick\\`"), [text("*escaped* and `tick`")]);
  assert.deepEqual(inline("``double `inner` ticks``"), [{ type: "code", text: "double `inner` ticks" }]);
});

test("a link leads only to http, https or mailto; any other keeps its text alone", () => {
  assert.deepEqual(inline("[the *site*](https://example.lan/a_(b)) here"), [
    { type: "link", href: "https://example.lan/a_(b)", children: [text("the "), { type: "em", children: [text("site")] }] },
    text(" here"),
  ]);
  assert.deepEqual(inline("[mail](mailto:a@example.lan \"title\")"), [
    { type: "link", href: "mailto:a@example.lan", children: [text("mail")] },
  ]);
  for (const href of ["javascript:alert(1)", "JaVaScRiPt:alert(1)", " javascript:alert(1)", "data:text/html,<b>",
    "#/sign-out", "/api/me", "vbscript:x", "<javascript:alert(1)>"]) {
    assert.deepEqual(inline(`[click](${href})`), [text("click")], href);
  }
  assert.deepEqual(inline("[not a link] (https://example.lan)"), [text("[not a link] (https://example.lan)")]);
});

test("nothing but the subset's nodes comes out, and markup stays text", () => {
  const hostile = [
    "<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "[x](javascript:alert(1))",
    "**<b>bold</b>**", "| <i>a</i> | b |\n|---|---|\n| [y](data:text/html,x) | `<s>` |",
    "- <iframe src=\"https://example.lan\">\n  1. [z](JAVASCRIPT:void(0))", "```html\n<script>x</script>\n```",
    "# <h1>title</h1>", "&lt;b&gt; &amp; \u0000 \u202e",
  ].join("\n\n");
  const tree = parse(hostile);
  const all = [...nodes(tree)];
  for (const node of tree) assert.ok(BLOCKS.includes(node.type), node.type);
  for (const node of all) assert.ok(BLOCKS.includes(node.type) || INLINES.includes(node.type), node.type);
  for (const node of all.filter((n) => n.type === "link")) assert.match(node.href, /^(https?:\/\/|mailto:)/i);
  const words = all.filter((n) => n.type === "text").map((n) => n.text).join(" ");
  assert.ok(words.includes("<script>alert(1)</script>"));
  assert.ok(words.includes("<img src=x onerror=alert(1)>"));
  assert.ok(words.includes("&lt;b&gt; &amp;"));
});

test("long runs of delimiters are read in a moment", () => {
  const started = Date.now();
  parse(`${"*a ".repeat(20000)}\n\n${"[".repeat(20000)}\n\n${"_x".repeat(20000)}\n\n${"`".repeat(5000)}`);
  assert.ok(Date.now() - started < 2000, `took ${Date.now() - started} ms`);
});
