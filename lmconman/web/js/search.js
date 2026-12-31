// Finding text as it is typed: which texts a query matches, and the part of a
// text to show for it.

const words = (query) => query.toLowerCase().split(/\s+/).filter(Boolean);

// Whether TEXT holds every word of QUERY, in any order and case; an empty
// query matches everything.
export function matches(text, query) {
  const lower = text.toLowerCase();
  return words(query).every((word) => lower.includes(word));
}

// At most about LENGTH characters of TEXT on one line, as [before, hit, after]:
// HIT is the first word of QUERY found in it, with some of the text before it, from
// the start of a word;
// or "" when there is none, and the text is shown from its start.
export function excerpt(text, query, length = 140) {
  const line = text.replace(/\s+/g, " ").trim();
  const lower = line.toLowerCase();
  const found = words(query).map((word) => ({ at: lower.indexOf(word), size: word.length })).filter(({ at }) => at !== -1)
    .sort((a, b) => a.at - b.at)[0];
  const cut = (from) => `${from > 0 ? "..." : ""}${line.slice(from, from + length)}${from + length < line.length ? "..." : ""}`;
  if (!found) return [cut(0), "", ""];
  let from = found.at + found.size <= length ? 0 : Math.max(0, found.at - Math.floor(length / 3));
  const space = line.indexOf(" ", from);
  if (from > 0 && space !== -1 && space < found.at) from = space + 1;
  const shown = cut(from);
  const at = found.at - from + (from > 0 ? 3 : 0);
  return [shown.slice(0, at), shown.slice(at, at + found.size), shown.slice(at + found.size)];
}

// PATH, the messages a conversation shows, as questions each with its reply:
// { ids, question, reply }, REPLY null while it has none.
export function exchanges(path) {
  const pairs = [];
  for (const message of path) {
    if (message.role === "user") pairs.push({ ids: [message.message_id], question: message, reply: null });
    else if (pairs.length) {
      const last = pairs[pairs.length - 1];
      last.ids.push(message.message_id);
      last.reply = message;
    }
  }
  return pairs;
}
