// A reply as the page shows it: the tree markdown.js makes of its text, built
// into elements with every piece of text set as text. A heading of level N
// becomes an h(N+2), at most h6, below the page's own h2s; each code block has
// a button that copies it; a link opens in a new tab.

import { h } from "./dom.js";
import { parse } from "./markdown.js";
import { copyButton } from "./ui.js";

const ALIGN = { left: "align-left", center: "align-center", right: "align-right" };

export function formatted(source) {
  return h("div", { class: "md" }, parse(source).map(block));
}

function block(node) {
  switch (node.type) {
    case "paragraph":
      return h("p", {}, node.children.map(inline));
    case "heading":
      return h(`h${Math.min(node.level + 2, 6)}`, { class: `md-h${node.level}` }, node.children.map(inline));
    case "code":
      return h("div", { class: "md-code" },
        h("div", { class: "md-code-head" }, h("span", {}, node.lang), copyButton(() => node.text, "Copy code")),
        h("pre", {}, h("code", {}, node.text)));
    case "list":
      return h(node.ordered ? "ol" : "ul", { start: node.ordered && node.start !== 1 ? node.start : null },
        node.items.map(item));
    case "table":
      return h("div", { class: "md-table" }, h("table", {},
        h("thead", {}, h("tr", {}, node.head.map((cell, n) => h("th", { class: ALIGN[node.align[n]] }, cell.map(inline))))),
        h("tbody", {}, node.rows.map((row) => h("tr", {},
          row.map((cell, n) => h("td", { class: ALIGN[node.align[n]] }, cell.map(inline))))))));
    default:
      return null;
  }
}

// A list item of one paragraph holds its text alone.
function item(blocks) {
  if (blocks.length === 1 && blocks[0].type === "paragraph") return h("li", {}, blocks[0].children.map(inline));
  return h("li", {}, blocks.map(block));
}

function inline(node) {
  switch (node.type) {
    case "text":
      return node.text;
    case "strong":
      return h("strong", {}, node.children.map(inline));
    case "em":
      return h("em", {}, node.children.map(inline));
    case "code":
      return h("code", {}, node.text);
    case "link":
      return h("a", { href: node.href, target: "_blank", rel: "noopener noreferrer" }, node.children.map(inline));
    case "break":
      return h("br");
    default:
      return null;
  }
}
