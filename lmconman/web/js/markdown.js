// Replies formatted from a subset of Markdown: paragraphs, headings, lists,
// bold and italic, inline code, code blocks, tables and links. parse() turns a
// reply into a tree of plain objects whose types are BLOCKS and INLINES alone;
// every other character of the reply stays text, and a link leads only to an
// http, https or mailto address. A line break within a paragraph is kept.

export const BLOCKS = ["paragraph", "heading", "code", "list", "table"];
export const INLINES = ["text", "strong", "em", "code", "link", "break"];

const SAFE_LINK = /^(https?:\/\/|mailto:)/i;
const PUNCTUATION = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~";
const WORD = /[\p{L}\p{N}]/u;
const SPACE = /\s/;

// How far ahead, in characters, a closing delimiter or bracket is looked for.
const REACH = 1000;

export function parse(source) {
  const lines = String(source ?? "").replace(/\r\n?/g, "\n").split("\n").map(expandTabs);
  return blocks(lines);
}

function expandTabs(line) {
  const indent = /^[ \t]*/.exec(line)[0];
  return indent.includes("\t") ? indent.replace(/\t/g, "    ") + line.slice(indent.length) : line;
}

function blocks(lines) {
  const out = [];
  let i = 0;
  while (i < lines.length) {
    if (!lines[i].trim()) i += 1;
    else if (fenceOf(lines[i])) i = code(lines, i, out);
    else if (headingOf(lines[i])) i = heading(lines, i, out);
    else if (tableAt(lines, i)) i = table(lines, i, out);
    else if (itemOf(lines[i])) i = list(lines, i, out);
    else i = paragraph(lines, i, out);
  }
  return out;
}

function startsBlock(lines, i) {
  return Boolean(fenceOf(lines[i]) || headingOf(lines[i]) || itemOf(lines[i]) || tableAt(lines, i));
}

// Code blocks: between fences of three or more ` or ~; one left open runs to
// the end of the reply.

function fenceOf(line) {
  const match = /^( {0,3})(`{3,}|~{3,})(.*)$/.exec(line);
  if (!match || (match[2][0] === "`" && match[3].includes("`"))) return null;
  return { indent: match[1].length, marker: match[2], lang: match[3].trim().split(/\s+/)[0] };
}

function closesFence(line, marker) {
  const match = /^ {0,3}(`{3,}|~{3,})[ \t]*$/.exec(line);
  return match !== null && match[1][0] === marker[0] && match[1].length >= marker.length;
}

function code(lines, start, out) {
  const fence = fenceOf(lines[start]);
  const body = [];
  let i = start + 1;
  while (i < lines.length && !closesFence(lines[i], fence.marker)) {
    const indent = /^ */.exec(lines[i])[0].length;
    body.push(lines[i].slice(Math.min(indent, fence.indent)));
    i += 1;
  }
  out.push({ type: "code", lang: fence.lang, text: body.join("\n") });
  return i + 1;
}

// Headings: one to six # and a space, with any closing #s left off.

function headingOf(line) {
  const match = /^ {0,3}(#{1,6})(?=[ \t]|$)/.exec(line);
  if (!match) return null;
  let text = line.slice(match[0].length).trim();
  let end = text.length;
  while (end > 0 && text[end - 1] === "#") end -= 1;
  if (end < text.length && (end === 0 || text[end - 1] === " " || text[end - 1] === "\t")) text = text.slice(0, end).trim();
  return { level: match[1].length, text };
}

function heading(lines, i, out) {
  const found = headingOf(lines[i]);
  out.push({ type: "heading", level: found.level, children: inline(found.text) });
  return i + 1;
}

// Tables: a row of cells between |, a row of dashes under it, with : for the
// alignment, and the rows below it.

function cellsOf(line) {
  let text = line.trim();
  if (text.startsWith("|")) text = text.slice(1);
  if (text.endsWith("|") && !text.endsWith("\\|")) text = text.slice(0, -1);
  const cells = [];
  let cell = "";
  for (let k = 0; k < text.length; k += 1) {
    if (text[k] === "\\" && text[k + 1] === "|") {
      cell += "|";
      k += 1;
    } else if (text[k] === "|") {
      cells.push(cell.trim());
      cell = "";
    } else {
      cell += text[k];
    }
  }
  cells.push(cell.trim());
  return cells;
}

function alignmentsOf(line) {
  if (!line.includes("|") || !line.includes("-")) return null;
  const alignments = [];
  for (const cell of cellsOf(line)) {
    if (!/^:?-+:?$/.test(cell)) return null;
    const left = cell.startsWith(":");
    const right = cell.endsWith(":");
    alignments.push(left && right ? "center" : right ? "right" : left ? "left" : null);
  }
  return alignments;
}

function tableAt(lines, i) {
  if (i + 1 >= lines.length || !lines[i].includes("|")) return null;
  const align = alignmentsOf(lines[i + 1]);
  if (!align) return null;
  const head = cellsOf(lines[i]);
  return head.length === align.length ? { head, align } : null;
}

function table(lines, start, out) {
  const { head, align } = tableAt(lines, start);
  const rows = [];
  let i = start + 2;
  while (i < lines.length && lines[i].trim() && lines[i].includes("|") && !fenceOf(lines[i]) && !headingOf(lines[i])) {
    const cells = cellsOf(lines[i]);
    rows.push(align.map((_, n) => inline(cells[n] ?? "")));
    i += 1;
  }
  out.push({ type: "table", align, head: head.map(inline), rows });
  return i;
}

// Lists: items marked by -, * or + or by a number and . or ); a line indented
// to an item's text belongs to that item, nested lists included.

function itemOf(line) {
  const match = /^( *)([-*+]|\d{1,9}[.)])(?:[ \t]+|$)/.exec(line);
  if (!match) return null;
  const ordered = /\d/.test(match[2]);
  return {
    indent: match[1].length, ordered, number: ordered ? parseInt(match[2], 10) : null,
    column: match[0].length, text: line.slice(match[0].length),
  };
}

function indentOf(line) {
  return /^ */.exec(line)[0].length;
}

function nextFilled(lines, i) {
  while (i < lines.length && !lines[i].trim()) i += 1;
  return i;
}

function list(lines, start, out) {
  const first = itemOf(lines[start]);
  const node = { type: "list", ordered: first.ordered, start: first.ordered ? first.number : 1, items: [] };
  let i = start;
  for (;;) {
    const item = itemOf(lines[i]);
    const body = [item.text];
    i += 1;
    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) {
        const next = nextFilled(lines, i);
        if (next < lines.length && indentOf(lines[next]) >= item.column) {
          body.push("");
          i += 1;
          continue;
        }
        break;
      }
      if (indentOf(line) >= item.column) {
        body.push(line.slice(item.column));
      } else if (startsBlock(lines, i)) {
        break;
      } else {
        body.push(line.trim());
      }
      i += 1;
    }
    node.items.push(blocks(body));
    const next = nextFilled(lines, i);
    const sibling = next < lines.length ? itemOf(lines[next]) : null;
    if (!sibling || sibling.ordered !== first.ordered) break;
    i = next;
  }
  out.push(node);
  return i;
}

// Paragraphs: lines of text up to a blank line or the start of another block.

function paragraph(lines, start, out) {
  const texts = [lines[start].trim()];
  let i = start + 1;
  while (i < lines.length && lines[i].trim() && !startsBlock(lines, i)) {
    texts.push(lines[i].trim());
    i += 1;
  }
  const children = [];
  texts.forEach((text, n) => {
    if (n > 0) children.push({ type: "break" });
    children.push(...inline(text));
  });
  out.push({ type: "paragraph", children });
  return i;
}

// Within a line: \ before punctuation keeps it as it is; `code`; [text](address);
// **bold**, __bold__, *italic*, _italic_ and ***both***. An _ inside a word,
// and a * or _ with a space after it, is text.

export function inline(text) {
  const nodes = [];
  let plain = "";
  const flush = () => {
    if (plain) nodes.push({ type: "text", text: plain });
    plain = "";
  };
  let i = 0;
  while (i < text.length) {
    const c = text[i];
    const link = c === "[" ? linkAt(text, i) : null;
    if (c === "\\" && i + 1 < text.length && PUNCTUATION.includes(text[i + 1])) {
      plain += text[i + 1];
      i += 2;
    } else if (c === "`") {
      const run = runAt(text, i, "`");
      const close = closingRun(text, i + run, run);
      if (close === -1) {
        plain += text.slice(i, i + run);
        i += run;
      } else {
        flush();
        nodes.push({ type: "code", text: codeText(text.slice(i + run, close)) });
        i = close + run;
      }
    } else if (link) {
      flush();
      const children = inline(link.label);
      if (SAFE_LINK.test(link.href)) nodes.push({ type: "link", href: link.href, children });
      else nodes.push(...children);
      i = link.end;
    } else if (c === "*" || c === "_") {
      const run = runAt(text, i, c);
      const found = emphasisAt(text, i, c, run);
      if (found) {
        flush();
        nodes.push(found.node);
        i = found.end;
      } else {
        plain += text.slice(i, i + run);
        i += run;
      }
    } else {
      plain += c;
      i += 1;
    }
  }
  flush();
  return nodes;
}

function runAt(text, i, c) {
  let end = i;
  while (text[end] === c) end += 1;
  return end - i;
}

// The start of the next run of exactly RUN backticks from FROM, or -1.
function closingRun(text, from, run) {
  let k = from;
  while (k < text.length) {
    if (text[k] !== "`") {
      k += 1;
      continue;
    }
    const found = runAt(text, k, "`");
    if (found === run) return k;
    k += found;
  }
  return -1;
}

function codeText(code) {
  return code.length >= 2 && code.startsWith(" ") && code.endsWith(" ") && code.trim() ? code.slice(1, -1) : code;
}

function linkAt(text, start) {
  let depth = 0;
  let k = start;
  for (; k < text.length && k - start < REACH; k += 1) {
    if (text[k] === "\\") k += 1;
    else if (text[k] === "[") depth += 1;
    else if (text[k] === "]" && --depth === 0) break;
  }
  if (depth !== 0 || text[k + 1] !== "(") return null;
  let m = k + 2;
  while (text[m] === " ") m += 1;
  let href;
  if (text[m] === "<") {
    const end = text.indexOf(">", m);
    if (end === -1) return null;
    href = text.slice(m + 1, end);
    m = end + 1;
  } else {
    const from = m;
    let parens = 0;
    while (m < text.length && !SPACE.test(text[m])) {
      if (text[m] === "(") parens += 1;
      else if (text[m] === ")" && parens-- === 0) break;
      m += 1;
    }
    href = text.slice(from, m);
  }
  while (text[m] === " ") m += 1;
  if (text[m] === '"' || text[m] === "'") {
    const end = text.indexOf(text[m], m + 1);
    if (end === -1) return null;
    m = end + 1;
    while (text[m] === " ") m += 1;
  }
  if (text[m] !== ")") return null;
  return { label: text.slice(start + 1, k), href: href.trim(), end: m + 1 };
}

function emphasisAt(text, start, c, run) {
  const after = text[start + run];
  if (run > 3 || after === undefined || SPACE.test(after)) return null;
  if (c === "_" && start > 0 && WORD.test(text[start - 1])) return null;
  for (let k = start + run; k < text.length && k - start < REACH;) {
    if (text[k] === "\\") {
      k += 2;
    } else if (text[k] === "`") {
      const found = runAt(text, k, "`");
      const close = closingRun(text, k + found, found);
      k = close === -1 ? k + found : close + found;
    } else if (text[k] !== c) {
      k += 1;
    } else {
      const found = runAt(text, k, c);
      const next = text[k + found];
      const closes = found === run && !SPACE.test(text[k - 1]) && (c !== "_" || next === undefined || !WORD.test(next));
      if (closes && k > start + run) {
        const children = inline(text.slice(start + run, k));
        const node = run === 1 ? { type: "em", children }
          : run === 2 ? { type: "strong", children }
            : { type: "strong", children: [{ type: "em", children }] };
        return { node, end: k + found };
      }
      k += found;
    }
  }
  return null;
}
