// Builds the website into the folder given, repo/ for `make site`:
//
//     node dev/tools/build_site.mjs repo
//
//  - copies site/
//  - copies what the website shares with the app into app/: the themes, the title's
//    font, the icons, and their licenses. They are not kept twice, so a theme changed in
//    the app is changed here too
//  - makes the manual's pages, in manual/, out of site/manual.html and docs/manual.md: one
//    for what comes before the first section, one for each ## section, with what it says
//    before its first ###, and one for each ###. A page is named by its heading's id
//  - checks every link within the website, and stops at one that leads nowhere
//
// It is JavaScript because the app's own Markdown reader is: lib/web/js/markdown.js reads
// the manual here as it reads a reply there, and nothing has to be installed. It takes no
// links but http, https and mailto, so the manual's links to its own sections are handed
// to it under an address nobody has, and turned back after.

import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, normalize, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const HERE = "https://this-manual.invalid/#";
const SHARED = [
  "themes.css", "favicon.svg", "apple-touch-icon.png",
  "vendor/source-serif-pro/SourceSerifPro-BoldIt.ttf.woff2", "vendor/source-serif-pro/LICENSE.md",
  "vendor/tabler-icons/outline/sun.svg", "vendor/tabler-icons/outline/moon.svg",
  "vendor/tabler-icons/outline/chevron-right.svg", "vendor/tabler-icons/LICENSE",
];

function fail(why) {
  console.error(why);
  process.exit(1);
}

// Loaded by its text: an older Node takes a .js file with no package.json beside it for
// CommonJS, and refuses its exports.
const reader = readFileSync(join(ROOT, "lib/web/js/markdown.js"), "utf8");
const { parse } = await import("data:text/javascript," + encodeURIComponent(reader));

const escaped = (text) => text.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const plain = (nodes) => nodes.map((n) => n.text ?? (n.children ? plain(n.children) : " ")).join("");

// The id GitHub gives a heading, so that a link to a section works in both places.
const slug = (text) => text.trim().toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, "").replace(/\s/g, "-");

const inline = (nodes) => nodes.map((n) => {
  switch (n.type) {
    case "text": return escaped(n.text);
    case "code": return `<code>${escaped(n.text)}</code>`;
    case "strong": case "em": return `<${n.type}>${inline(n.children)}</${n.type}>`;
    case "link": return `<a href="${escaped(n.href)}">${inline(n.children)}</a>`;
    // The manual's lines end where a paragraph does; the app keeps a break inside one.
    case "break": return "\n";
    default: return fail(`the manual has a "${n.type}", which the website cannot show`);
  }
}).join("");

// The manual's pages, each with the file it goes into, its title, its own HTML, and the
// contents as they stand beside it.
function manual(markdown) {
  const tree = parse(markdown.replaceAll("](#", `](${HERE}`));
  const used = new Map();
  const files = new Map();
  const pages = [];
  for (const n of tree) {
    if (n.type === "heading") {
      const name = slug(plain(n.children));
      const before = used.get(name) ?? 0;
      used.set(name, before + 1);
      const heading = { level: n.level, id: before ? `${name}-${before}` : name, text: plain(n.children), html: inline(n.children) };
      if (n.level <= 3) {
        const section = n.level === 3 ? pages.findLast((page) => page.level === 2) : null;
        pages.push({ ...heading, file: pages.length ? `${heading.id}.html` : "index.html", section, blocks: [], headings: [] });
      } else {
        pages.at(-1).headings.push(heading);
      }
      files.set(heading.id, pages.at(-1).file);
      n.id = heading.id;
    }
    if (!pages.length) fail("the manual has to begin with its title");
    pages.at(-1).blocks.push(n);
  }

  // A link to a section, from any of the pages: to its page, and to its place in it.
  const address = (id) => {
    const file = files.get(id) ?? fail(`the manual has a link to #${id}, which names no section`);
    return pages.some((page) => page.id === id) ? file : `${file}#${id}`;
  };
  const under = (page) => pages.filter((other) => other.section === page);
  const level = (n, page) => n.level - page.level + 1;

  const block = (n, page) => {
    switch (n.type) {
      case "paragraph": return `<p>${inline(n.children)}</p>`;
      case "code": return `<pre><code>${escaped(n.text)}</code></pre>`;
      case "list": {
        const tag = n.ordered ? "ol" : "ul";
        const start = n.ordered && n.start !== 1 ? ` start="${n.start}"` : "";
        return `<${tag}${start}>\n${n.items.map((item) => `<li>${item.map((inner) => block(inner, page)).join("\n")}</li>`).join("\n")}\n</${tag}>`;
      }
      case "table": {
        const row = (cells, tag) => `<tr>${cells.map((cell) => `<${tag}>${inline(cell)}</${tag}>`).join("")}</tr>`;
        return `<div class="table"><table>\n<thead>${row(n.head, "th")}</thead>\n<tbody>\n${n.rows.map((r) => row(r, "td")).join("\n")}\n</tbody>\n</table></div>`;
      }
      // A page's own heading is its h1, and those within it follow from there.
      case "heading": return n.level === page.level
        ? `<h1>${inline(n.children)}</h1>`
        : `<h${level(n, page)} id="${n.id}"><a class="heading-link" href="#${n.id}">${inline(n.children)}</a></h${level(n, page)}>`;
      default: return fail(`the manual has a "${n.type}", which the website cannot show`);
    }
  };

  // The contents beside PAGE: every section with its pages, every page with its
  // headings, and those PAGE is in open.
  const contents = (page) => {
    const entry = (to, html, inside, open) => {
      const link = `<a href="${to}"${to === page.file ? ' aria-current="page"' : ""}>${html}</a>`;
      return inside.length
        ? `<li><details${open ? " open" : ""}><summary>${link}</summary>\n<ul>\n${inside.join("\n")}\n</ul></details></li>`
        : `<li>${link}</li>`;
    };
    const own = (p) => p.headings.filter((h) => h.level === p.level + 1).map((h) => entry(`${p.file}#${h.id}`, h.html, []));
    const sections = pages.filter((p) => p.level === 2).map((s) => entry(s.file, s.html,
      [...own(s), ...under(s).map((p) => entry(p.file, p.html, own(p), p === page))], s === page || s === page.section));
    return `<ul>\n${entry("index.html", "Manual", [])}\n${sections.join("\n")}\n</ul>`;
  };

  return pages.map((page, at) => {
    const body = page.blocks.map((n) => block(n, page));
    if (page.section) body.unshift(`<nav class="within"><a href="${page.section.file}">${page.section.html}</a></nav>`);
    if (page.level === 2 && under(page).length) {
      body.push(`<nav class="pages-within" aria-label="In this section">\n<ul>\n${
        under(page).map((p) => `<li><a href="${p.file}">${p.html}</a></li>`).join("\n")}\n</ul></nav>`);
    }
    const [before, after] = [pages[at - 1], pages[at + 1]];
    body.push(`<nav class="around" aria-label="Previous and next">${
      before ? `<a rel="prev" href="${before.file}"><span>Previous</span>${before.html}</a>` : ""}${
      after ? `<a rel="next" href="${after.file}"><span>Next</span>${after.html}</a>` : ""}</nav>`);
    const html = body.join("\n").split(`href="${HERE}`).map((part, n) => {
      if (n === 0) return part;
      const end = part.indexOf('"');
      return `href="${address(part.slice(0, end))}${part.slice(end)}`;
    }).join("");
    const title = at === 0 ? page.text : `${page.text} -- ${page.section ? `${page.section.text} -- ` : ""}LMconman manual`;
    return { file: page.file, title: escaped(title), html, contents: contents(page) };
  });
}

function fill(page, mark, html) {
  if (page.split(mark).length !== 2) fail(`site/manual.html needs "${mark}" once`);
  return page.replace(mark, () => html);
}

// Every href and src of the pages, and every url() of their styles, that stays within
// the website. What is outside it is not asked for.
function check(out) {
  const pages = new Map([...readdirSync(out), ...readdirSync(join(out, "manual")).map((name) => `manual/${name}`)]
    .filter((name) => name.endsWith(".html")).map((name) => [name, readFileSync(join(out, name), "utf8")]));
  const wrong = [];
  for (const [name, html] of pages) {
    for (const [, target] of html.matchAll(/\s(?:href|src)="([^"]*)"/g)) {
      if (/^(https?:|mailto:)/.test(target)) continue;
      const [path, id] = target.split("#");
      const file = path === "" ? name : normalize(join(dirname(name), path.endsWith("/") ? `${path}index.html` : path));
      if (!existsSync(join(out, file))) wrong.push(`${name}: ${target} is not there`);
      else if (id !== undefined && !pages.get(file)?.includes(` id="${id}"`)) wrong.push(`${name}: ${target} names no section`);
    }
  }
  for (const [, target] of readFileSync(join(out, "style.css"), "utf8").matchAll(/url\("([^"]*)"\)/g)) {
    if (!existsSync(join(out, target))) wrong.push(`style.css: ${target} is not there`);
  }
  if (wrong.length) fail(`the website has links that lead nowhere:\n  ${wrong.join("\n  ")}`);
}

if (process.argv.length !== 3) fail("usage: node dev/tools/build_site.mjs FOLDER");
const out = resolve(process.argv[2]);
mkdirSync(out, { recursive: true });
// The manual's pages from a build before this one, whose sections may have other names now.
rmSync(join(out, "manual"), { recursive: true, force: true });
mkdirSync(join(out, "manual"));
const SHELL = join(ROOT, "site/manual.html");
cpSync(join(ROOT, "site"), out, { recursive: true, filter: (from) => from !== SHELL });
for (const name of SHARED) {
  mkdirSync(dirname(join(out, "app", name)), { recursive: true });
  cpSync(join(ROOT, "lib/web", name), join(out, "app", name));
}
const shell = readFileSync(SHELL, "utf8");
for (const { file, title, html, contents } of manual(readFileSync(join(ROOT, "docs/manual.md"), "utf8"))) {
  const page = fill(fill(fill(shell, "<!-- title -->", title), "<!-- contents -->", contents), "<!-- manual -->", html);
  writeFileSync(join(out, "manual", file), page);
}
check(out);
console.log(`  ok  the website is built into ${process.argv[2]}/`);
