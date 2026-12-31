// A conversation's settings, in a dialog: the system prompt, and the output
// limit, which an empty field leaves to the model's server. CONTEXT, the
// model's window, is said beside the limit when it is known. THEMES, the theme
// buttons, head it in a line of their own, which app.css shows only on a phone.
// Resolves to { system_prompt, output_limit }, or null when the dialog is closed.

import { h } from "../dom.js";
import { dialog, field } from "../ui.js";

let prompts = 0;

export function settingsDialog({ systemPrompt, outputLimit, context, themes }) {
  const id = `system-prompt-${++prompts}`;
  const prompt = h("textarea", { id, class: "input", rows: "6", spellcheck: "true" });
  prompt.value = systemPrompt || "";
  const limit = field("Output limit", { type: "number", min: "1", step: "1", inputmode: "numeric", placeholder: "The server's own" },
    context ? `The longest reply, in tokens. The model holds ${context.toLocaleString("en-US")} tokens in all.`
      : "The longest reply, in tokens.");
  limit.input.value = outputLimit ? String(outputLimit) : "";
  const problem = h("p", { class: "hint problem", role: "alert" });
  const content = [
    themes ? h("div", { class: "dialog-themes" }, h("span", { class: "dialog-themes-label" }, "Theme"), themes) : null,
    h("div", { class: "field" }, h("label", { for: id }, "System prompt"), prompt,
      h("p", { class: "hint" }, "Sent first, before every message of this conversation.")),
    limit.el, problem];
  return dialog({
    title: "Conversation settings", icon: "settings", content, focus: prompt,
    actions: [{
      label: "Save", kind: "main",
      press: () => {
        const text = limit.input.value.trim();
        const number = Number(text);
        if (text && !(Number.isInteger(number) && number > 0)) {
          problem.textContent = "The output limit is a whole number above 0, or empty.";
          limit.input.focus();
          return undefined;
        }
        return { system_prompt: prompt.value, output_limit: text ? number : null };
      },
    }],
  });
}
