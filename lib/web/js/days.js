// Conversations grouped by the day they last changed: Today, Yesterday, and
// each earlier day by its date.

const DAY = 24 * 60 * 60 * 1000;

function startOfDay(date) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

// The heading of DATE's day, seen on NOW, with the date in LOCALE's words.
export function dayLabel(date, now = new Date(), locale = undefined) {
  const days = Math.round((startOfDay(now) - startOfDay(date)) / DAY);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  const options = { weekday: "short", month: "short", day: "numeric" };
  if (date.getFullYear() !== now.getFullYear()) options.year = "numeric";
  return new Intl.DateTimeFormat(locale, options).format(date);
}

// CONVERSATIONS, most recently changed first, in groups of { label,
// conversations } by the day of their updated_at.
export function byDay(conversations, now = new Date(), locale = undefined) {
  const groups = [];
  for (const conversation of conversations) {
    const label = dayLabel(new Date(conversation.updated_at), now, locale);
    const last = groups[groups.length - 1];
    if (last && last.label === label) last.conversations.push(conversation);
    else groups.push({ label, conversations: [conversation] });
  }
  return groups;
}
