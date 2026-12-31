// The context meter's words and bar, from what POST .../count gives: the
// tokens the conversation and its draft take, whether that is exact, and the
// model's window, when it is known.

const NUMBER = new Intl.NumberFormat("en-US");

// N tokens in a few characters: 950, 1.2k, 131k, 1.5M.
export function compact(n) {
  if (n < 1000) return String(n);
  if (n < 10000) return `${(n / 1000).toFixed(1).replace(/\.0$/, "")}k`;
  if (n < 1000000) return `${Math.round(n / 1000)}k`;
  return `${(n / 1000000).toFixed(1).replace(/\.0$/, "")}M`;
}

// What the meter shows for COUNT: its TEXT, ~ marking an estimate; how full the
// window is, as a FRACTION from 0 to 1; its LEVEL, "ok", "high" from nine
// tenths of the window, "over" past it, or "unknown" without a window; and a
// TITLE that says it in full.
export function meterParts(count) {
  const mark = count.exact ? "" : "~";
  const window = count.window;
  const said = [window ? `${NUMBER.format(count.tokens)} of ${NUMBER.format(window)} tokens`
    : `${NUMBER.format(count.tokens)} tokens; the model's window is not known`];
  if (!count.exact) said.push("estimated");
  if (count.window_assumed) said.push("the window is assumed, since the server does not say it");
  if (count.images_left_out) said.push(`${count.images_left_out} ${count.images_left_out === 1 ? "image" : "images"} not counted`);
  return {
    text: window ? `${mark}${compact(count.tokens)} / ${compact(window)}` : `${mark}${compact(count.tokens)}`,
    fraction: window ? Math.min(count.tokens / window, 1) : 0,
    level: !window ? "unknown" : count.tokens > window ? "over" : count.tokens >= 0.9 * window ? "high" : "ok",
    title: said.join("; "),
  };
}
