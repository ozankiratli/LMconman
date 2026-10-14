// The chat: the conversations by day in the sidebar, with new, rename and
// delete; the top bar, with the model picker, the context meter and the
// conversation's settings; the open conversation; and the composer, whose
// Send becomes Stop while a reply streams. #/chat is a new conversation, made
// when its first message is sent; #/chat/ID opens one. On a phone the sidebar
// is a drawer the top bar opens. With no model to talk to, the conversation
// says how to get one.

import { ApiError, api, stream } from "../api.js";
import { byDay } from "../days.js";
import { h, icon } from "../dom.js";
import { refusal } from "../messages.js";
import { meterParts } from "../meter.js";
import { conversationOf } from "../routes.js";
import { bandSlot, brand, confirmDialog } from "../ui.js";
import { modelPicker } from "./picker.js";
import { settingsDialog } from "./settings.js";
import { failedBand, liveReply, personMessage, replyMessage } from "./thread.js";

// A model the picker lists: one that chats, or one not known either way that
// is not known to transcribe.
function talks(model) {
  return model.chat === true || (model.chat === null && model.speech !== true);
}

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function noModels() {
  return h("div", { class: "empty enter" }, icon("plug"), h("h2", {}, "No model to talk to yet"),
    h("p", {}, "Add an LLM connection to start. Only the administrator can add one. If you are seeing this, please contact your administrator."));
}

export async function chat(app, allModels) {
  const models = allModels.filter(talks);
  const coarse = window.matchMedia("(pointer: coarse)");
  const state = {
    conversations: await api("GET", "conversations"),
    // The open conversation, as GET conversations/ID gives it, and its
    // messages; null and none for a new one.
    conversation: null,
    path: [],
    opened: undefined,
    // A new conversation's model and settings, until its first message.
    model: null,
    settings: { system_prompt: "", output_limit: null },
    // The reply streaming: { controller, live, base, person }.
    reply: null,
    // The person's message being edited.
    editing: null,
  };

  // The sidebar ------------------------------------------------------------------

  const shell = h("div", { class: "shell", dataset: { drawer: "closed" } });
  const setDrawer = (open) => {
    shell.dataset.drawer = open ? "open" : "closed";
    menu.setAttribute("aria-expanded", String(open));
  };
  const menu = h("button", {
    type: "button", class: "button button-icon menu", "aria-label": "Conversations", "aria-expanded": "false",
    "aria-controls": "sidebar", onclick: () => setDrawer(shell.dataset.drawer !== "open"),
  }, icon("menu-2"));

  const list = h("nav", { class: "sidebar-list", "aria-label": "Conversations" });
  const sidebar = h("aside", { id: "sidebar", class: "sidebar" },
    h("div", { class: "sidebar-brand" }, brand()),
    h("a", {
      class: "button new-chat", href: "#/chat",
      onclick: (event) => {
        setDrawer(false);
        if (state.conversation === null && conversationOf(location.hash) === null) {
          event.preventDefault();
          input.focus();
        }
      },
    }, icon("plus"), "New chat"),
    list,
    h("div", { class: "sidebar-foot" },
      h("span", { class: "who", title: app.me.username }, app.me.display_name),
      h("button", { type: "button", class: "button button-icon", "aria-label": "Sign out", title: "Sign out", onclick: () => app.signOut() },
        icon("logout"))));

  function drawList() {
    if (state.conversations.length === 0) {
      list.replaceChildren(h("p", { class: "quiet" }, "No conversations yet."));
      return;
    }
    list.replaceChildren(...byDay(state.conversations).map((group) => h("section", { class: "day" },
      h("h2", { class: "day-label" }, group.label),
      h("ul", { class: "entries" }, group.conversations.map(entry)))));
  }

  function entry(conversation) {
    const id = conversation.conversation_id;
    const open = state.conversation?.conversation_id === id;
    const title = conversation.title || "Untitled";
    const item = h("li", { class: open ? "entry open" : "entry" },
      h("a", { class: "entry-link", href: `#/chat/${id}`, "aria-current": open ? "page" : null, onclick: () => setDrawer(false) },
        title),
      h("span", { class: "entry-actions" },
        h("button", {
          type: "button", class: "button button-icon button-quiet button-small", "aria-label": `Rename ${title}`, title: "Rename",
          onclick: () => rename(item, conversation),
        }, icon("pencil")),
        h("button", {
          type: "button", class: "button button-icon button-quiet button-small", "aria-label": `Delete ${title}`, title: "Delete",
          onclick: () => remove(conversation),
        }, icon("trash"))));
    return item;
  }

  async function refreshList() {
    try {
      state.conversations = await api("GET", "conversations");
    } catch (error) {
      failed(error);
      return;
    }
    drawList();
  }

  function rename(item, conversation) {
    const field = h("input", { class: "input entry-input", maxlength: "200", "aria-label": "Title" });
    field.value = conversation.title;
    let finished = false;
    const finish = async (save) => {
      if (finished) return;
      finished = true;
      const title = field.value.trim();
      if (save && title !== conversation.title) {
        try {
          const changed = await api("PUT", `conversations/${conversation.conversation_id}/title`, { title });
          if (state.conversation?.conversation_id === changed.conversation_id) state.conversation = changed;
        } catch (error) {
          failed(error);
        }
      }
      await refreshList();
    };
    field.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        finish(true);
      } else if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        finish(false);
      }
    });
    field.addEventListener("blur", () => finish(true));
    item.replaceChildren(field);
    field.focus();
    field.select();
  }

  async function remove(conversation) {
    const id = conversation.conversation_id;
    let count = null;
    try {
      count = (await api("GET", `conversations/${id}/messages`)).length;
    } catch {
      count = null;
    }
    const confirmed = await confirmDialog({
      title: "Delete this conversation?", icon: "trash", action: "Delete",
      lines: [h("strong", {}, conversation.title || "Untitled"),
        count === null ? null : `${count} ${count === 1 ? "message" : "messages"}`],
    });
    if (!confirmed) return;
    try {
      await api("DELETE", `conversations/${id}`);
    } catch (error) {
      failed(error);
      return;
    }
    if (state.conversation?.conversation_id === id) {
      history.replaceState(null, "", "#/chat");
      await open(null);
    }
    await refreshList();
  }

  // The top bar --------------------------------------------------------------------

  const picker = modelPicker(models, choose);
  const meterText = h("span", { class: "meter-text" });
  const meterFill = h("span", { class: "meter-fill" });
  const meter = h("div", { class: "meter", hidden: true }, meterText, h("span", { class: "meter-bar" }, meterFill));
  const settingsButton = h("button", {
    type: "button", class: "button button-icon", "aria-label": "Conversation settings", title: "Conversation settings",
    onclick: () => openSettings(),
  }, icon("settings"));

  const currentModel = () => (state.conversation
    ? models.find((model) => model.model_id === state.conversation.model_id) || null
    : state.model);

  function drawTop() {
    const model = currentModel();
    picker.show(model, model ? null : state.conversation?.model_name);
    picker.disable(models.length === 0 || state.reply !== null);
    settingsButton.disabled = models.length === 0 || state.reply !== null;
  }

  async function choose(model) {
    if (!state.conversation) {
      state.model = model;
      drawAll();
      return;
    }
    try {
      state.conversation = await api("PUT", `conversations/${state.conversation.conversation_id}/model`, { model_id: model.model_id });
    } catch (error) {
      failed(error);
      return;
    }
    drawAll();
    measureSoon();
  }

  async function openSettings() {
    const current = state.conversation || state.settings;
    const chosen = await settingsDialog({
      systemPrompt: current.system_prompt, outputLimit: current.output_limit, context: currentModel()?.context,
    });
    if (!chosen) return;
    if (!state.conversation) {
      state.settings = chosen;
      return;
    }
    try {
      state.conversation = await api("PUT", `conversations/${state.conversation.conversation_id}/settings`, chosen);
    } catch (error) {
      failed(error);
      return;
    }
    measureSoon();
  }

  let meterTimer = 0;
  let meterTicket = 0;
  const measureSoon = () => {
    clearTimeout(meterTimer);
    meterTimer = setTimeout(measure, 400);
  };

  async function measure() {
    const ticket = ++meterTicket;
    if (state.reply) return;
    if (!state.conversation || !currentModel()) {
      meter.hidden = true;
      return;
    }
    try {
      const count = await api("POST", `conversations/${state.conversation.conversation_id}/count`,
        { content: input.value, parent_id: parentFor() });
      if (ticket !== meterTicket) return;
      const parts = meterParts(count);
      meterText.textContent = parts.text;
      meter.title = parts.title;
      meter.setAttribute("aria-label", `Context: ${parts.title}`);
      meter.dataset.level = parts.level;
      meterFill.style.transform = `scaleX(${parts.fraction})`;
      meter.hidden = false;
    } catch {
      if (ticket === meterTicket) meter.hidden = true;
    }
  }

  // The conversation ------------------------------------------------------------------

  const conversation = h("section", { class: "conversation", "aria-label": "Conversation" });
  const status = h("p", { class: "visually-hidden", role: "status" });
  let stick = true;
  conversation.addEventListener("scroll", () => {
    stick = conversation.scrollHeight - conversation.scrollTop - conversation.clientHeight < 80;
  });
  const toBottom = () => {
    conversation.scrollTop = conversation.scrollHeight;
    stick = true;
  };
  const keepAtBottom = () => {
    if (stick) conversation.scrollTop = conversation.scrollHeight;
  };

  const lastMessage = () => state.path[state.path.length - 1];
  const unanswered = () => state.conversation !== null && lastMessage()?.role === "user";
  const parentFor = () => {
    if (state.editing) return state.editing.parent_id;
    return lastMessage()?.role === "assistant" ? lastMessage().message_id : null;
  };

  function drawThread() {
    const busy = state.reply !== null;
    const shown = busy ? state.reply.base : state.path;
    if (models.length === 0 && !state.conversation) {
      conversation.replaceChildren(noModels());
      conversation.classList.remove("has-thread");
      return;
    }
    if (!busy && shown.length === 0) {
      const model = currentModel();
      conversation.replaceChildren(h("div", { class: "empty enter" }, h("h2", {}, "A new conversation"),
        h("p", {}, model ? `Write to ${model.name} below to start.` : "Choose a model above to start.")));
      conversation.classList.remove("has-thread");
      return;
    }
    let lastPerson = -1;
    shown.forEach((message, n) => {
      if (message.role === "user") lastPerson = n;
    });
    const items = shown.map((message, n) => (message.role === "user"
      ? personMessage(message, !busy && n === lastPerson ? edit : null)
      : replyMessage(message, !busy && n === shown.length - 1 ? { onRegenerate: regenerate, onRetry: regenerate } : {})));
    if (busy) {
      if (state.reply.person !== null) items.push(personMessage({ content: state.reply.person }, null));
      items.push(state.reply.live.el);
    } else if (unanswered()) {
      items.push(failedBand("This message has no reply.", () => answer(lastMessage())));
    }
    conversation.replaceChildren(h("div", { class: "thread" }, items));
    conversation.classList.add("has-thread");
    if (stick) toBottom();
  }

  // The composer ------------------------------------------------------------------

  const band = bandSlot();
  const input = h("textarea", { class: "input composer-input", rows: "1", "aria-label": "Message" });
  const send = h("button", { type: "button", onclick: () => (state.reply ? state.reply.controller.abort() : submit()) });
  const editBar = h("div", { class: "edit-bar", hidden: true }, icon("pencil"), h("span", { class: "edit-text" }, "Editing your last message"),
    h("button", {
      type: "button", class: "button button-icon button-quiet button-small", "aria-label": "Stop editing", title: "Stop editing",
      onclick: () => cancelEdit(),
    }, icon("x")));
  const fit = () => {
    input.style.height = "auto";
    input.style.height = `${input.scrollHeight}px`;
  };
  input.addEventListener("input", () => {
    fit();
    measureSoon();
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing && !coarse.matches) {
      event.preventDefault();
      submit();
    } else if (event.key === "Escape" && state.editing) {
      event.preventDefault();
      cancelEdit();
    }
  });

  function drawComposer() {
    const model = currentModel();
    input.disabled = !model;
    input.placeholder = model ? `Message ${model.name}` : models.length ? "Choose a model above" : "Message";
    editBar.hidden = !state.editing;
    if (state.reply) {
      send.className = "button composer-send";
      send.replaceChildren(icon("player-stop"), h("span", { class: "label" }, "Stop"));
      send.setAttribute("aria-label", "Stop");
      send.disabled = false;
    } else {
      send.className = "button button-main composer-send";
      send.replaceChildren(icon("send"), h("span", { class: "label" }, "Send"));
      send.setAttribute("aria-label", "Send");
      send.disabled = !model || (unanswered() && !state.editing);
    }
  }

  function edit(message) {
    state.editing = message;
    input.value = message.content;
    drawComposer();
    fit();
    input.focus();
    measureSoon();
  }

  function cancelEdit() {
    state.editing = null;
    input.value = "";
    drawComposer();
    fit();
    input.focus();
    measureSoon();
  }

  // Sending and the replies -----------------------------------------------------------

  function failed(error) {
    if (error instanceof ApiError && error.status === 401) {
      app.go("#/sign-in");
      return;
    }
    band.show(refusal(error instanceof ApiError ? error.key : "unexpected"));
  }

  async function create() {
    const { conversation_id: id } = await api("POST", "conversations", { model_id: state.model.model_id });
    const { system_prompt: systemPrompt, output_limit: outputLimit } = state.settings;
    if (systemPrompt.trim() || outputLimit) {
      await api("PUT", `conversations/${id}/settings`, { system_prompt: systemPrompt, output_limit: outputLimit });
    }
    state.conversation = await api("GET", `conversations/${id}`);
    state.path = [];
    state.opened = id;
    history.replaceState(null, "", `#/chat/${id}`);
  }

  async function submit() {
    const text = input.value;
    if (!text.trim() || state.reply || !currentModel() || (unanswered() && !state.editing)) return;
    const editing = state.editing;
    const body = { content: text, parent_id: parentFor() };
    try {
      if (!state.conversation) await create();
    } catch (error) {
      failed(error);
      return;
    }
    const base = editing ? state.path.slice(0, state.path.indexOf(editing)) : state.path;
    state.editing = null;
    input.value = "";
    fit();
    await converse("messages", body, base, text);
  }

  function regenerate(reply) {
    const at = state.path.findIndex((message) => message.message_id === reply.message_id);
    converse("regenerate", { parent_id: reply.parent_id }, state.path.slice(0, at), null);
  }

  function answer(message) {
    converse("regenerate", { parent_id: message.message_id }, state.path, null);
  }

  // Streams the reply to KIND, "messages" or "regenerate", with BODY, showing
  // BASE, the person's message PERSON when there is one, and the reply as it
  // comes; then shows the conversation as stored.
  async function converse(kind, body, base, person) {
    const id = state.conversation.conversation_id;
    const newest = Math.max(0, ...state.path.map((message) => message.message_id));
    const reply = {
      controller: new AbortController(), base, person,
      live: liveReply(currentModel()?.name || state.conversation.model_name, keepAtBottom),
    };
    state.reply = reply;
    band.clear();
    drawAll();
    toBottom();
    let outcome = null;
    try {
      await stream(`conversations/${id}/${kind}`, body, reply.controller.signal, (event) => {
        if (event.event === "user") refreshList();
        else if (event.event === "delta") reply.live.add(event.data.content, event.data.reasoning);
        else if (event.event === "failed") outcome = "failed";
        else if (event.event === "done") outcome = "done";
        else if (event.event === "error") outcome = new ApiError(500, event.data);
      });
    } catch (error) {
      if (error.name !== "AbortError") outcome = error;
    }
    if (state.reply !== reply) return;
    const stopped = reply.controller.signal.aborted;
    await settle(id, stopped, newest);
    if (state.reply !== reply) return;
    state.reply = null;
    drawAll();
    if (outcome instanceof Error) failed(outcome);
    status.textContent = stopped ? "Reply stopped." : outcome === "done" ? "Reply finished." : "The reply failed.";
    measureSoon();
  }

  // Reads the conversation as stored, after a reply. A stopped reply is stored
  // as the browser goes away, so its conversation is read again for a few
  // moments until it holds a reply newer than NEWEST.
  async function settle(id, stopped, newest) {
    for (let attempt = 0; attempt < (stopped ? 8 : 1); attempt += 1) {
      if (attempt > 0) await pause(250);
      try {
        state.path = await api("GET", `conversations/${id}/messages`);
      } catch (error) {
        failed(error);
        return;
      }
      const last = lastMessage();
      if (!stopped || (last?.role === "assistant" && last.message_id > newest)) break;
    }
    try {
      [state.conversation, state.conversations] = await Promise.all(
        [api("GET", `conversations/${id}`), api("GET", "conversations")]);
    } catch (error) {
      failed(error);
    }
  }

  // Stops a reply streaming and leaves it, as opening another conversation does.
  function leave() {
    if (!state.reply) return;
    state.reply.controller.abort();
    state.reply = null;
  }

  // Opening a conversation ---------------------------------------------------------------

  function drawAll() {
    drawList();
    drawTop();
    drawThread();
    drawComposer();
  }

  function defaultModel() {
    for (const listed of state.conversations) {
      const model = models.find((m) => m.model_id === listed.model_id);
      if (model) return model;
    }
    return models[0] || null;
  }

  async function open(id) {
    if (state.opened === id) return;
    state.opened = id;
    leave();
    state.editing = null;
    input.value = "";
    band.clear();
    if (id === null) {
      state.conversation = null;
      state.path = [];
      state.model = defaultModel();
      state.settings = { system_prompt: "", output_limit: null };
    } else {
      try {
        const [found, path] = await Promise.all([api("GET", `conversations/${id}`), api("GET", `conversations/${id}/messages`)]);
        if (state.opened !== id) return;
        state.conversation = found;
        state.path = path;
      } catch (error) {
        if (state.opened !== id) return;
        if (error instanceof ApiError && error.key === "no_such_conversation") {
          history.replaceState(null, "", "#/chat");
          await open(null);
        } else {
          state.opened = undefined;
        }
        failed(error);
        return;
      }
    }
    drawAll();
    fit();
    requestAnimationFrame(toBottom);
    measureSoon();
  }

  const main = h("main", { class: "main" },
    h("header", { class: "topbar" }, menu, picker.el, h("span", { class: "topbar-space" }), meter, settingsButton),
    conversation,
    h("footer", { class: "composer" }, band.el, editBar, h("div", { class: "composer-row" }, input, send)),
    status);
  shell.append(sidebar, h("div", { class: "scrim", onclick: () => setDrawer(false) }), main);
  shell.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && shell.dataset.drawer === "open") {
      setDrawer(false);
      menu.focus();
    }
  });

  await open(conversationOf(location.hash));
  return { name: "chat", el: shell, onRoute: (hash) => open(conversationOf(hash)), leave };
}
