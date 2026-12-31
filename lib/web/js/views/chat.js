// The chat: the conversations by day in the sidebar, with new, rename, export
// and delete, Transcribe under New chat, and at its foot Administration for an
// admin, and one's own name, which opens profile settings; the top bar, with the model picker,
// the context meter, the high contrast and the light and dark buttons and the
// conversation's settings, whose dialog holds those two buttons in their place
// on a phone; the open conversation; and the composer, with images to attach
// while the model may be sent them, the microphone while a model is known to
// transcribe, and Send, which becomes Stop while a reply streams. A reply goes
// on when the page opens something else, the list marking its conversation,
// and opening it again shows the reply as it comes. #/chat is a
// new conversation, made when its first message is sent; #/chat/ID opens one;
// #/transcribe, #/profile and #/admin show their screens beside the list. On a
// phone the sidebar covers the screen when the top bar opens it, under the logo
// and a Close that app.css shows only there. With no model to talk to, the
// conversation says how to get one.

import { ApiError, api, stream } from "../api.js";
import { byDay } from "../days.js";
import { h, icon, replace } from "../dom.js";
import { offer } from "../filelist.js";
import { readsImages, speechModels } from "../media.js";
import { failure, refusal } from "../messages.js";
import { meterParts } from "../meter.js";
import { conversationOf, panelOf } from "../routes.js";
import { applyTheme, contrasted, flipped, isDark } from "../theme.js";
import { bandSlot, brand, confirmDialog } from "../ui.js";
import { adminPanel } from "./admin.js";
import { attachments } from "./attachments.js";
import { chooseChats, chooseMessages, exportDialog } from "./exports.js";
import { finder, reveal, searchGlyph } from "./finder.js";
import { microphone } from "./microphone.js";
import { modelPicker } from "./picker.js";
import { profilePanel } from "./profile.js";
import { settingsDialog } from "./settings.js";
import { failedBand, liveReply, personMessage, replyMessage } from "./thread.js";
import { dictationChoice, transcribePanel } from "./transcribe.js";

// A model the picker lists: one that chats, or one not known either way that
// is not known to transcribe.
function talks(model) {
  return model.chat === true || (model.chat === null && model.speech !== true);
}

// How often the list is read again while it marks a reply being written, in
// milliseconds.
const LIST_EVERY_MS = 3000;

function noModels() {
  return h("div", { class: "empty enter" }, icon("plug"), h("h2", {}, "No model to talk to yet"),
    h("p", {}, "Add an LLM connection to start. Only the administrator can add one. If you are seeing this, please contact your administrator."));
}

export async function chat(app, allModels) {
  const models = allModels.filter(talks);
  const speech = speechModels(allModels);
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
    // The reply streaming: { id, controller, live, base, person, stopping },
    // ID its conversation's, PERSON the { content, files } of the person's
    // message sent with it, or null.
    reply: null,
    // The person's message being edited.
    editing: null,
    // A switch of the open conversation's model not stored yet.
    choosing: null,
    // The screen shown beside the list in place of a conversation, by name, and
    // its tab.
    panel: null,
    tab: null,
    // Whether administration changed the models since the chat was drawn.
    stale: false,
  };

  // The sidebar ------------------------------------------------------------------

  const shell = h("div", { class: "shell", dataset: { drawer: "closed" } });
  const setDrawer = (open) => {
    shell.dataset.drawer = open ? "open" : "closed";
    menu.setAttribute("aria-expanded", String(open));
  };
  // Opening the list moves the focus to the open conversation, or to New chat.
  const menu = h("button", {
    type: "button", class: "button button-icon menu", "aria-label": "Conversations", "aria-expanded": "false",
    "aria-controls": "sidebar",
    onclick: () => {
      const open = shell.dataset.drawer !== "open";
      setDrawer(open);
      if (open) (list.querySelector(".entry.open .entry-link") || newChat).focus();
    },
  }, icon("menu-2"));

  const list = h("nav", { class: "sidebar-list", "aria-label": "Conversations" });
  const newChat = h("a", {
    class: "button new-chat", href: "#/chat",
    onclick: (event) => {
      setDrawer(false);
      if (state.opened === null && conversationOf(location.hash) === null && !panelOf(location.hash)) {
        event.preventDefault();
        input.focus();
      }
    },
  }, icon("plus"), "New chat");
  const transcribeLink = h("a", { class: "button transcribe-link", href: "#/transcribe", onclick: () => setDrawer(false) },
    icon("wave-sine"), "Transcribe");
  // Shown where the top bar has no room for the search, as on a phone.
  const searchButton = h("button", {
    type: "button", class: "button search-link",
    onclick: () => {
      setDrawer(false);
      search.open();
    },
  }, searchGlyph(), "Search");
  const filesLink = h("a", { class: "button files-link", href: "#/profile/files", onclick: () => setDrawer(false) },
    icon("photo"), "Files");
  const foot = h("div", { class: "sidebar-foot" });
  const sidebar = h("aside", { id: "sidebar", class: "sidebar" },
    h("div", { class: "sidebar-head" },
      h("a", { class: "sidebar-brand", href: "#/chat", title: "Home", onclick: () => setDrawer(false) }, brand()),
      h("button", {
        type: "button", class: "button button-icon button-quiet sidebar-close", "aria-label": "Close",
        onclick: () => {
          setDrawer(false);
          menu.focus();
        },
      }, icon("x"))),
    newChat,
    transcribeLink,
    searchButton,
    list,
    filesLink,
    foot);

  // The sidebar's links to the screens beside the list: Transcribe, under New
  // chat; Files, under the list, which opens that tab of profile settings; and
  // at the foot Administration, for an admin, and one's own name,
  // which opens profile settings, beside Sign out. The screen shown, PANEL
  // at TAB, is marked, by Files alone at its tab.
  function drawLinks(panel, tab) {
    const files = panel === "profile" && tab === "files";
    for (const [link, here] of [[transcribeLink, panel === "transcribe"], [filesLink, files]]) {
      if (here) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    replace(foot,
      app.me.role === "admin" ? h("a", {
        class: "button button-quiet side-link", href: "#/admin", "aria-current": panel === "admin" ? "page" : null,
        onclick: () => setDrawer(false),
      }, icon("users"), "Administration") : null,
      h("div", { class: "foot-row" },
        h("a", {
          class: "button button-quiet side-link who", href: "#/profile", title: `${app.me.username}, profile settings`,
          "aria-current": panel === "profile" && !files ? "page" : null, onclick: () => setDrawer(false),
        }, icon("user"), h("span", { class: "who-name" }, app.me.display_name)),
        h("button", { type: "button", class: "button button-icon", "aria-label": "Sign out", title: "Sign out", onclick: () => app.signOut() },
          icon("logout"))));
  }

  // Draws the list, and reads it again in LIST_EVERY_MS while it marks a
  // reply being written.
  let listTimer = 0;
  function drawList() {
    clearTimeout(listTimer);
    if (state.conversations.some((listed) => listed.replying)) listTimer = setTimeout(refreshList, LIST_EVERY_MS);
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
        title, conversation.replying ? h("span", { class: "visually-hidden" }, ", a reply is being written") : null),
      conversation.replying ? h("span", { class: "entry-replying", title: "A reply is being written" }) : null,
      h("span", { class: "entry-actions" },
        h("button", {
          type: "button", class: "button button-icon button-quiet button-small", "aria-label": `Rename ${title}`, title: "Rename",
          onclick: () => rename(item, conversation),
        }, icon("pencil")),
        h("button", {
          type: "button", class: "button button-icon button-quiet button-small", "aria-label": `Export ${title}`, title: "Export",
          onclick: () => exportDialog({
            title: "Export this conversation", lines: [h("strong", {}, title)],
            path: () => `conversations/${id}/export`, name: "conversation",
            more: [{ label: "Choose messages", icon: "check", press: () => chooseMessages(id) },
              { label: "Choose chats", icon: "check", press: () => chooseChats(id) }],
          }),
        }, icon("download")),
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

  // Asks before deleting CONVERSATION, offering, when it has files no other
  // conversation uses, to delete them too.
  async function remove(conversation) {
    const id = conversation.conversation_id;
    let count = null;
    let own = [];
    let unknown = null;
    try {
      count = (await api("GET", `conversations/${id}/messages`)).length;
    } catch {
      count = null;
    }
    try {
      own = await api("GET", `conversations/${id}/files`);
    } catch (error) {
      unknown = `Its files could not be looked up, and will be kept. ${refusal(error instanceof ApiError ? error.key : "unexpected")}`;
    }
    const files = h("input", { type: "checkbox" });
    const confirmed = await confirmDialog({
      title: "Delete this conversation?", icon: "trash", action: "Delete",
      lines: [h("strong", {}, conversation.title || "Untitled"),
        count === null ? null : `${count} ${count === 1 ? "message" : "messages"}`,
        own.length ? h("label", { class: "choice choice-hinted" }, files, h("span", { class: "choice-text" }, offer(own),
          h("span", { class: "hint" }, `No other chat uses ${own.length === 1 ? "it" : "them"}.`))) : null,
        unknown],
    });
    if (!confirmed) return;
    try {
      await api("DELETE", `conversations/${id}${files.checked ? "?with_files=true" : ""}`);
    } catch (error) {
      failed(error);
      return;
    }
    const panel = panelOf(location.hash);
    if (panel?.name === "profile" && panel.tab === "files") await showPanel(panel);
    if (state.conversation?.conversation_id === id) {
      history.replaceState(null, "", "#/chat");
      await open(null);
    }
    await refreshList();
  }

  // The top bar --------------------------------------------------------------------

  const picker = modelPicker(models, choose, speech.known.length > 0,
    async () => new Set((await api("GET", "models/loaded")).loaded));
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

  // Switches the conversation's model; sending waits until the switch is
  // stored, in state.choosing.
  async function choose(model) {
    if (!state.conversation) {
      state.model = model;
      drawAll();
      return;
    }
    const switching = api("PUT", `conversations/${state.conversation.conversation_id}/model`, { model_id: model.model_id });
    state.choosing = switching;
    try {
      state.conversation = await switching;
    } catch (error) {
      failed(error);
      return;
    } finally {
      if (state.choosing === switching) state.choosing = null;
    }
    drawAll();
    measureSoon();
  }

  async function openSettings() {
    const current = state.conversation || state.settings;
    dialogThemes = themeButtons();
    const chosen = await settingsDialog({
      systemPrompt: current.system_prompt, outputLimit: current.output_limit, context: currentModel()?.context,
      themes: dialogThemes,
    });
    dialogThemes = null;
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
        { content: input.value, parent_id: parentFor(), file_ids: images.ids() });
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
      ? personMessage(message, !busy && n === lastPerson ? edit : null, chooseVersion)
      : replyMessage(message, !busy && n === shown.length - 1
        ? { onRegenerate: regenerate, onRetry: regenerate, onExport: exportReply, onChoose: chooseVersion }
        : { onExport: exportReply, onChoose: chooseVersion })));
    if (busy) {
      if (state.reply.person !== null) items.push(personMessage(state.reply.person, null, null));
      items.push(state.reply.live.el);
    } else if (unanswered()) {
      items.push(failedBand("This message has no reply.", () => answer(lastMessage())));
    }
    conversation.replaceChildren(h("div", { class: "thread" }, items));
    conversation.classList.add("has-thread");
    if (stick) toBottom();
  }

  // Disables the arrows between versions while a reply streams, a message is
  // being edited, or a switch is being stored.
  function lockVersions() {
    const locked = state.reply !== null || state.editing !== null || state.choosing !== null;
    for (const versions of conversation.querySelectorAll(".versions")) versions.disabled = locked;
  }

  // Shows the version MESSAGE_ID in its place, with the newest below it, as
  // the backend stores the choice; sending waits for it, in state.choosing.
  // The arrows stay where they were on the screen, and the one pressed, STEP,
  // keeps the focus, or the other when there is nothing further.
  async function chooseVersion(messageId, step) {
    const id = state.conversation.conversation_id;
    const versionsOf = (message) => conversation.querySelector(`.versions[data-message="${message}"]`);
    const current = state.path.find((message) => message.version_ids?.includes(messageId));
    const before = versionsOf(current?.message_id)?.getBoundingClientRect().top;
    const switching = (async () => {
      await api("POST", `messages/${messageId}/choose`);
      const path = await api("GET", `conversations/${id}/messages`);
      if (state.conversation?.conversation_id === id && !state.reply) state.path = path;
    })();
    state.choosing = switching;
    lockVersions();
    try {
      await switching;
    } catch (error) {
      failed(error);
    } finally {
      if (state.choosing === switching) state.choosing = null;
    }
    if (state.conversation?.conversation_id !== id || state.reply) return;
    drawAll();
    const shown = versionsOf(messageId);
    if (shown) {
      if (before !== undefined) conversation.scrollTop += shown.getBoundingClientRect().top - before;
      (shown.querySelector(`[data-step="${step}"]:enabled`) || shown.querySelector("button:enabled"))?.focus({ preventScroll: true });
    }
    measureSoon();
  }

  // The composer ------------------------------------------------------------------

  const band = bandSlot();
  const input = h("textarea", { class: "input composer-input", rows: "1", "aria-label": "Message" });
  const send = h("button", { type: "button", onclick: () => (state.reply ? stop() : submit()) });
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
    } else if (event.key === "Escape" && mic.recording()) {
      event.preventDefault();
      mic.cancel();
    } else if (event.key === "Escape" && state.editing) {
      event.preventDefault();
      cancelEdit();
    }
  });

  const images = attachments({
    onChange: () => {
      drawComposer();
      measureSoon();
    },
    onError: (error) => failed(error),
  });
  const imageInput = h("input", { type: "file", accept: "image/*", multiple: true, class: "visually-hidden", tabindex: "-1", "aria-hidden": "true" });
  imageInput.addEventListener("change", () => {
    images.add([...imageInput.files]);
    imageInput.value = "";
  });
  const imageButton = h("button", {
    type: "button", class: "button button-icon", "aria-label": "Attach images", title: "Attach images",
    onclick: () => imageInput.click(),
  }, icon("photo"));
  const mic = microphone({
    choice: () => dictationChoice(allModels),
    onText: (text) => {
      const gap = input.value && !/\s$/.test(input.value) ? " " : "";
      input.value += gap + text;
      fit();
      input.focus();
      drawComposer();
      measureSoon();
    },
    onError: (error) => failed(error),
  });

  function drawComposer() {
    const model = currentModel();
    input.disabled = !model;
    input.placeholder = model ? `Message ${model.name}` : models.length ? "Choose a model above" : "Message";
    editBar.hidden = !state.editing;
    imageButton.hidden = !readsImages(model);
    mic.button.hidden = speech.known.length === 0;
    lockVersions();
    if (state.reply) {
      send.className = "button composer-send";
      send.replaceChildren(icon("player-stop"), h("span", { class: "label" }, "Stop"));
      send.setAttribute("aria-label", "Stop");
      send.disabled = state.reply.stopping;
    } else {
      send.className = "button button-main composer-send";
      send.replaceChildren(icon("send"), h("span", { class: "label" }, "Send"));
      send.setAttribute("aria-label", "Send");
      send.disabled = !model || images.busy() || (unanswered() && !state.editing);
    }
  }

  // Takes MESSAGE into the composer, unless a switch is being stored, which
  // may take it off the path.
  function edit(message) {
    if (state.choosing) return;
    state.editing = message;
    input.value = message.content;
    images.clear(false);
    images.reuse(message.files || []);
    drawComposer();
    fit();
    input.focus();
    measureSoon();
  }

  function cancelEdit() {
    state.editing = null;
    input.value = "";
    images.clear(false);
    drawComposer();
    fit();
    input.focus();
    measureSoon();
  }

  // Sending and the replies -----------------------------------------------------------

  // Says why a request failed, in the band; a session gone is left to app.js,
  // which sends the page to signing in.
  function failed(error) {
    if (error instanceof ApiError && error.key === "session_invalid") return;
    if (!(error instanceof ApiError)) band.show(refusal("unexpected"));
    else if (error.key === "transcription_failed" && error.body.reason) band.show(failure(error.body.reason));
    else band.show(refusal(error.key));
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

  // Sends what the composer holds. A message the backend refuses before it is
  // added, its images included, goes back into the composer.
  async function submit() {
    if (state.choosing) await state.choosing.catch(() => null);
    const text = input.value;
    const files = images.ids();
    if ((!text.trim() && files.length === 0) || state.reply || !currentModel() || images.busy()) return;
    if (unanswered() && !state.editing) return;
    const editing = state.editing;
    const body = { content: text, parent_id: parentFor(), file_ids: files };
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
    const added = await converse("messages", body, base, { content: text, files: images.shown() });
    if (!added && !input.value) {
      state.editing = editing;
      input.value = text;
      fit();
      drawComposer();
    }
  }

  function regenerate(reply) {
    const at = state.path.findIndex((message) => message.message_id === reply.message_id);
    converse("regenerate", { parent_id: reply.parent_id }, state.path.slice(0, at), null);
  }

  function answer(message) {
    converse("regenerate", { parent_id: message.message_id }, state.path, null);
  }

  function exportReply(reply) {
    exportDialog({
      title: "Export this reply", lines: ["The reply, with the message it answers."],
      path: () => `messages/${reply.message_id}/export`, name: "reply",
      more: [{ label: "Choose messages", icon: "check",
        press: () => chooseMessages(state.conversation.conversation_id, reply.message_id) }],
    });
  }

  // Sends BODY to KIND, "messages" or "regenerate", and shows the reply as
  // receive does, with BASE and PERSON. True when the backend added the
  // person's message, after which its images are the message's.
  async function converse(kind, body, base, person) {
    let added = false;
    const id = state.conversation.conversation_id;
    await receive(id, `conversations/${id}/${kind}`, body, base, person, () => {
      added = true;
      images.clear(true);
      refreshList();
    });
    return added;
  }

  // Follows the reply being written in the open conversation ID, from its
  // first event, showing the path up to TO, the message it answers.
  function join(id, to) {
    const at = state.path.findIndex((message) => message.message_id === to);
    receive(id, `conversations/${id}/reply`, undefined, at === -1 ? state.path : state.path.slice(0, at + 1), null,
      () => {});
  }

  // Streams the reply PATH gives, sent BODY, or got when it is undefined,
  // showing BASE, the person's message PERSON when there is one, and the
  // reply as it comes, and calling ON_USER when the backend added the
  // person's message; then shows the conversation ID as stored. A reply that
  // ended before it was followed is not one that failed.
  async function receive(id, path, body, base, person, onUser) {
    const reply = {
      id, controller: new AbortController(), base, person, stopping: false,
      live: liveReply(currentModel()?.name || state.conversation.model_name, keepAtBottom),
    };
    state.reply = reply;
    band.clear();
    drawAll();
    toBottom();
    let outcome = null;
    try {
      await stream(path, body, reply.controller.signal, (event) => {
        if (event.event === "user") onUser();
        else if (event.event === "queue") reply.live.place(event.data.ahead);
        else if (event.event === "delta") reply.live.add(event.data.content, event.data.reasoning);
        else if (event.event === "failed") outcome = "failed";
        else if (event.event === "done") outcome = event.data.state === "stopped" ? "stopped" : "done";
        else if (event.event === "error") outcome = new ApiError(500, event.data);
      });
    } catch (error) {
      if (error.name !== "AbortError") outcome = error;
    }
    if (state.reply !== reply) return;
    if (outcome instanceof ApiError && outcome.key === "no_such_reply") outcome = null;
    const trouble = await settle(id);
    if (state.reply !== reply) return;
    state.reply = null;
    drawAll();
    if (trouble) failed(trouble);
    if (outcome instanceof Error) failed(outcome);
    status.textContent = outcome === "stopped" ? "Reply stopped." : outcome === "done" ? "Reply finished."
      : outcome === null ? "" : "The reply failed.";
    measureSoon();
  }

  // Reads the conversation ID as stored, after a reply; gives what refused
  // it, or null.
  async function settle(id) {
    try {
      [state.path, state.conversation, state.conversations] = await Promise.all(
        [api("GET", `conversations/${id}/messages`), api("GET", `conversations/${id}`), api("GET", "conversations")]);
    } catch (error) {
      return error;
    }
    return null;
  }

  // Asks the backend to stop the reply streaming; its stream ends with it,
  // once it is stored as stopped.
  async function stop() {
    const reply = state.reply;
    if (reply.stopping) return;
    reply.stopping = true;
    drawComposer();
    try {
      await api("POST", `conversations/${reply.id}/stop`);
    } catch (error) {
      if (error instanceof ApiError && error.key === "no_such_reply") return;
      reply.stopping = false;
      if (state.reply === reply) drawComposer();
      failed(error);
    }
  }

  // Stops following the reply streaming, as opening another conversation
  // does; the reply goes on.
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

  // Lets the message being written go: its text, its images and a recording.
  function dropDraft() {
    state.editing = null;
    input.value = "";
    images.clear(false);
    mic.cancel();
  }

  async function open(id) {
    if (state.opened === id) return;
    state.opened = id;
    leave();
    dropDraft();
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
    if (state.conversation?.replying) join(id, state.conversation.replying_to);
    else drawAll();
    fit();
    requestAnimationFrame(toBottom);
    measureSoon();
  }

  // The screens beside the list ---------------------------------------------------------

  // The theme buttons: high contrast, pressed while it is on, which turns it
  // on and off, keeping light or dark; and light and dark, marked with the theme
  // in use, a sun in a light one, a moon in a dark one and a ring of its colors
  // in one's custom theme, which switches between them, keeping high contrast.
  // While the custom theme is on, dark goes on to it, and it to light; it has no
  // high contrast to turn on. Each stores the account's theme.
  const deviceDark = window.matchMedia("(prefers-color-scheme: dark)");
  function themeButtons() {
    const store = async (next) => {
      applyTheme(next, app.me.custom_theme);
      try {
        changed(await api("PUT", "me/theme", { theme: next }));
      } catch (error) {
        failed(error);
      }
    };
    const next = flipped(app.me.theme, deviceDark.matches, app.me.custom_theme_on);
    const own = app.me.theme === "custom";
    const high = app.me.theme.endsWith("-hc");
    const label = next === "custom" ? "Switch to your custom theme"
      : isDark(next, false) ? "Switch to the dark theme" : "Switch to the light theme";
    return h("span", { class: "theme-buttons" },
      h("button", {
        type: "button", class: "button button-icon contrast-toggle", "aria-label": "High contrast", disabled: own,
        "aria-pressed": String(high),
        title: own ? "A custom theme has no high contrast" : high ? "Turn high contrast off" : "Turn high contrast on",
        onclick: () => store(contrasted(app.me.theme, deviceDark.matches)),
      }, h("span", { class: "contrast-glyph", "aria-hidden": "true" })),
      h("button", {
        type: "button", class: "button button-icon theme-toggle", "aria-label": label, title: label,
        onclick: () => store(next),
      }, own ? h("span", { class: "custom-glyph", "aria-hidden": "true" }) : icon(isDark(app.me.theme, deviceDark.matches) ? "moon" : "sun")));
  }

  // The theme buttons in the chat's top bar, in a screen's, and in the
  // conversation's settings while their dialog is open.
  let chatThemes = themeButtons();
  let panelThemes = null;
  let dialogThemes = null;

  // Puts fresh theme buttons in the place of OLD, and returns them.
  function redrawn(old) {
    const fresh = themeButtons();
    old.replaceWith(fresh);
    return fresh;
  }
  const topbar = h("header", { class: "topbar" }, h("div", { class: "topbar-side" }, menu, picker.el),
    h("div", { class: "topbar-side topbar-end" }, meter, chatThemes, settingsButton));

  // The search in the top bar shown, and what was picked in it: the chat's id,
  // the message's, and the words searched, kept in app through a chat drawn
  // again.
  const search = finder((id, message, query) => {
    app.found = { id, message, query };
    if (location.hash === `#/chat/${id}`) reach();
    else location.hash = `#/chat/${id}`;
  });

  // Shows the message picked in the search once its chat is open, choosing the
  // version that holds it when the chat shows another.
  async function reach() {
    const { id, message, query } = app.found || {};
    app.found = null;
    if (!message || state.conversation?.conversation_id !== id) return;
    if (state.choosing) await state.choosing.catch(() => {});
    if (!state.path.some((each) => each.message_id === message)) {
      if (state.reply || state.editing) {
        band.show("That message is in another version of this chat. Look for it again once the reply is finished, or the editing stopped.");
        return;
      }
      await chooseVersion(message, -1);
    }
    requestAnimationFrame(() => {
      const shown = conversation.querySelector(`.message[data-message="${message}"]`);
      if (!shown) return;
      reveal(shown, query);
      stick = false;
    });
  }
  const composer = h("footer", { class: "composer" }, band.el, editBar, mic.status, images.el,
    h("div", { class: "composer-row" }, imageButton, mic.button, imageInput, input, send));
  const main = h("main", { class: "main" });

  // Takes ME, one's own account as the backend gives it after a change, and
  // draws again what shows it.
  function changed(me) {
    const before = app.me;
    app.me = me;
    applyTheme(me.theme, me.custom_theme);
    drawLinks(state.panel, state.tab);
    chatThemes = redrawn(chatThemes);
    if (panelThemes) panelThemes = redrawn(panelThemes);
    if (dialogThemes) dialogThemes = redrawn(dialogThemes);
    if (before.role !== me.role && state.panel === "profile") showPanel({ name: "profile" });
  }

  function showChat() {
    state.panel = null;
    state.tab = null;
    drawLinks(null, null);
    if (main.firstChild === topbar) return;
    topbar.firstChild.prepend(menu);
    topbar.firstChild.after(search.el);
    main.replaceChildren(topbar, conversation, composer, status);
  }

  const TITLES = { transcribe: "Transcribe", profile: "Profile settings", admin: "Administration" };

  // Shows the screen PANEL names, as routes.js's panelOf gives it, beside the
  // list. Administration, to one who is not an admin, is profile settings.
  async function showPanel(panel) {
    if (panel.name === "admin" && app.me.role !== "admin") {
      history.replaceState(null, "", "#/profile");
      await showPanel({ name: "profile", tab: "account" });
      return;
    }
    leave();
    dropDraft();
    state.opened = panel.name;
    state.panel = panel.name;
    state.tab = panel.tab;
    state.conversation = null;
    state.path = [];
    drawLinks(panel.name, panel.tab);
    drawList();
    let body;
    try {
      if (panel.name === "transcribe") body = transcribePanel(allModels, startChat);
      else if (panel.name === "profile") body = await profilePanel(app, panel.tab, changed, () => { state.stale = true; }, refreshList);
      else body = await adminPanel(app, panel.tab, () => { state.stale = true; });
    } catch (error) {
      if (error instanceof ApiError && error.key === "session_invalid") return;
      const trouble = bandSlot();
      trouble.show(refusal(error instanceof ApiError ? error.key : "unexpected"));
      body = h("div", { class: "settings" }, h("div", { class: "settings-inner" }, trouble.el));
    }
    if (state.panel !== panel.name) return;
    panelThemes = themeButtons();
    main.replaceChildren(h("header", { class: "topbar topbar-panel" },
      h("div", { class: "topbar-side" }, menu, h("h1", { class: "topbar-title" }, TITLES[panel.name])), search.el,
      h("div", { class: "topbar-side topbar-end" }, panelThemes)), body, status);
  }

  // Opens a new conversation with TEXT, a transcript, in its composer.
  async function startChat(text) {
    history.pushState(null, "", "#/chat");
    showChat();
    await open(null);
    input.value = text;
    fit();
    drawComposer();
    input.focus();
  }

  // Follows the address: a screen beside the list, or a conversation. Leaving
  // administration or profile settings after a change to the models draws the
  // chat again, with the models as they now are.
  async function follow(hash) {
    const panel = panelOf(hash);
    if (state.stale && panel?.name !== "admin" && panel?.name !== "profile") {
      app.redraw();
      return;
    }
    if (panel) {
      await showPanel(panel);
      return;
    }
    showChat();
    await open(conversationOf(hash));
    reach();
  }

  shell.append(sidebar, main);
  shell.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && shell.dataset.drawer === "open") {
      setDrawer(false);
      menu.focus();
    }
  });

  await follow(location.hash);
  return {
    name: "chat", el: shell, onRoute: follow,
    leave: () => {
      leave();
      dropDraft();
      clearTimeout(listTimer);
    },
  };
}
