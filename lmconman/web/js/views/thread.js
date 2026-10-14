// The messages of a conversation. The person's are on the right, the last
// one with Edit. Each reply is under the name of the model that wrote it,
// with its reasoning folded away above it, formatted, and with Copy, and
// Regenerate on the last; a reply that failed is a band with Retry on the
// last. A reply still streaming holds a line being written until its first
// word.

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

export function personMessage(message, onEdit) {
  return h("article", { class: "message person", "aria-label": "You" },
    h("div", { class: "bubble" }, message.content),
    onEdit ? h("div", { class: "message-actions" },
      h("button", { type: "button", class: "button button-quiet button-small", onclick: () => onEdit(message) },
        icon("pencil"), "Edit")) : null);
}

// A stored reply; ON_REGENERATE and ON_RETRY are given for the last one, when
// nothing is streaming.
export function replyMessage(message, { onRegenerate, onRetry }) {
  const name = message.model_name || "a model no longer listed";
  return h("article", { class: "message reply", "aria-label": `Reply from ${name}` },
    modelName(message.model_name),
    message.reasoning ? h("details", { class: "reasoning" }, h("summary", {}, linesOf(message.reasoning)),
      h("div", { class: "reasoning-text" }, message.reasoning)) : null,
    message.content ? formatted(message.content) : null,
    message.state === "failed" ? failedBand(failure(message.error), onRetry ? () => onRetry(message) : null) : [
      message.state === "stopped" ? h("p", { class: "quiet stopped" }, "Stopped") : null,
      h("div", { class: "message-actions" },
        message.content ? copyButton(() => message.content, "Copy reply") : null,
        onRegenerate ? h("button", {
          type: "button", class: "button button-icon button-quiet", "aria-label": "Regenerate", title: "Regenerate",
          onclick: () => onRegenerate(message),
        }, icon("refresh")) : null),
    ]);
}

// A reply as it streams from the model NAME: add() takes each piece of its
// text and reasoning, and the reply is drawn again once per frame, after
// which ON_DRAW is called.
export function liveReply(name, onDraw) {
  const summary = h("summary");
  const thought = h("div", { class: "reasoning-text" });
  const reasoning = h("details", { class: "reasoning", hidden: true }, summary, thought);
  const body = h("div", { class: "reply-body" });
  const placeholder = writing();
  const el = h("article", { class: "message reply live", "aria-label": `Reply from ${name || "the model"}`, "aria-busy": "true" },
    modelName(name), reasoning, body, placeholder);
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
