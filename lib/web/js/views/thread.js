// The messages of a conversation. The person's are on the right, their images
// as thumbnails above them, the last one with Edit. Each reply is under the
// name of the model that wrote it, with its reasoning folded away above it,
// formatted, and with Copy, Regenerate on the last, and Export; a reply that
// failed is a band with Retry on the last. A message with other versions in
// its place says which it is, between two arrows that show the others. A
// reply still streaming holds a line being written until its first word.

import { h, icon } from "../dom.js";
import { formatted } from "../format.js";
import { failure } from "../messages.js";
import { copyButton, writing } from "../ui.js";

function linesOf(text) {
  const lines = text.split("\n").filter((line) => line.trim()).length;
  return `Reasoning, ${lines} ${lines === 1 ? "line" : "lines"}`;
}

function modelName(name) {
  return h("p", { class: "model-name" }, name || "A model no longer listed");
}

// A band saying why something failed, with Retry when ON_RETRY is given.
export function failedBand(text, onRetry) {
  return h("div", { class: "band band-action", role: "alert" }, icon("alert-triangle"), h("span", { class: "band-text" }, text),
    onRetry ? h("button", { type: "button", class: "button button-on-band", onclick: onRetry }, icon("refresh"), "Retry") : null);
}

// An image a message holds, as a thumbnail that opens it whole in a new tab.
function thumbnail(file) {
  const address = `api/files/${file.file_id}`;
  return h("a", { class: "thumb", href: address, target: "_blank", rel: "noopener", title: file.name },
    h("img", { src: address, alt: file.name, loading: "lazy" }));
}

// Which version MESSAGE is of those in its place, between an arrow to the one
// before and one to the one after, which give ON_CHOOSE its id; null when it
// is the only one. Disabling the fieldset disables both arrows.
function versions(message, onChoose) {
  const ids = message.version_ids || [];
  if (ids.length < 2) return null;
  const at = ids.indexOf(message.message_id);
  const arrow = (step, label) => h("button", {
    type: "button", class: "button button-icon button-quiet button-small", dataset: { step }, "aria-label": label, title: label,
    disabled: ids[at + step] === undefined, onclick: () => onChoose(ids[at + step], step),
  }, icon(step < 0 ? "chevron-left" : "chevron-right"));
  return h("fieldset", { class: "versions", "aria-label": "Versions", dataset: { message: message.message_id } },
    arrow(-1, "Earlier version"),
    h("span", { class: "versions-text", "aria-label": `Version ${at + 1} of ${ids.length}`, role: "img" }, `${at + 1} / ${ids.length}`),
    arrow(1, "Later version"));
}

// A message of the person's; ON_EDIT is given for the last one, when nothing
// is streaming, and ON_CHOOSE for a stored one. A message left with neither
// text nor a file held an image since deleted.
export function personMessage(message, onEdit, onChoose) {
  const images = (message.files || []).filter((file) => file.kind === "image");
  const others = versions(message, onChoose);
  return h("article", { class: "message person", "aria-label": "You", dataset: message.message_id ? { message: message.message_id } : null },
    images.length ? h("div", { class: "thumbs" }, images.map(thumbnail)) : null,
    message.content ? h("div", { class: "bubble" }, message.content) : null,
    !message.content.trim() && !message.files?.length ? h("p", { class: "quiet image-deleted" }, "Image deleted") : null,
    others || onEdit ? h("div", { class: "message-actions" }, others,
      onEdit ? h("button", { type: "button", class: "button button-quiet button-small", onclick: () => onEdit(message) },
        icon("pencil"), "Edit") : null) : null);
}

// A stored reply; ON_REGENERATE and ON_RETRY are given for the last one, when
// nothing is streaming, and ON_EXPORT and ON_CHOOSE for any.
export function replyMessage(message, { onRegenerate, onRetry, onExport, onChoose }) {
  const name = message.model_name || "a model no longer listed";
  const others = versions(message, onChoose);
  return h("article", { class: "message reply", "aria-label": `Reply from ${name}`, dataset: { message: message.message_id } },
    modelName(message.model_name),
    message.reasoning ? h("details", { class: "reasoning" }, h("summary", {}, linesOf(message.reasoning)),
      h("div", { class: "reasoning-text" }, message.reasoning)) : null,
    message.content ? formatted(message.content) : null,
    message.state === "failed" ? [
      failedBand(failure(message.error), onRetry ? () => onRetry(message) : null),
      others ? h("div", { class: "message-actions" }, others) : null,
    ] : [
      message.state === "stopped" ? h("p", { class: "quiet stopped" }, "Stopped") : null,
      h("div", { class: "message-actions" }, others,
        message.content ? copyButton(() => message.content, "Copy reply") : null,
        onRegenerate ? h("button", {
          type: "button", class: "button button-icon button-quiet", "aria-label": "Regenerate", title: "Regenerate",
          onclick: () => onRegenerate(message),
        }, icon("refresh")) : null,
        onExport ? h("button", {
          type: "button", class: "button button-icon button-quiet", "aria-label": "Export", title: "Export",
          onclick: () => onExport(message),
        }, icon("download")) : null),
    ]);
}

// A reply as it streams from the model NAME: place() takes the number of
// requests ahead of it in a line, shown in place of the line being written
// until it is 0; add() takes each piece of its text and reasoning, and the
// reply is drawn again once per frame, after which ON_DRAW is called.
export function liveReply(name, onDraw) {
  const summary = h("summary");
  const thought = h("div", { class: "reasoning-text" });
  const reasoning = h("details", { class: "reasoning", hidden: true }, summary, thought);
  const body = h("div", { class: "reply-body" });
  const placeholder = writing();
  const inLine = h("p", { class: "quiet in-line", role: "status", hidden: true });
  const el = h("article", { class: "message reply live", "aria-label": `Reply from ${name || "the model"}`, "aria-busy": "true" },
    modelName(name), reasoning, body, placeholder, inLine);
  let content = "";
  let reasoningText = "";
  let drawing = false;

  function draw() {
    drawing = false;
    if (reasoningText) {
      reasoning.hidden = false;
      summary.textContent = linesOf(reasoningText);
      thought.textContent = reasoningText;
    }
    if (content) {
      placeholder.remove();
      body.replaceChildren(formatted(content));
    }
    onDraw();
  }

  return {
    el,
    place(ahead) {
      inLine.textContent = `In line, ${ahead} ahead`;
      inLine.hidden = ahead === 0;
      placeholder.hidden = ahead > 0;
      onDraw();
    },
    add(piece, reasoningPiece) {
      content += piece || "";
      reasoningText += reasoningPiece || "";
      if (!drawing && (piece || reasoningPiece)) {
        drawing = true;
        requestAnimationFrame(draw);
      }
    },
  };
}
