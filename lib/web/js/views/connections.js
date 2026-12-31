// The connections of SCOPE: "admin", the household's, in administration's
// Connections tab, or "own", one's own, in profile settings, in a card: Refresh
// all, which checks them all, Add connection, and every connection, with its
// protocol, whether it has a key and its last check, and an edit button in its
// corner. Under the card, the models of the connection chosen: what each can do
// and its window, as the server reported them unless set here. Add connection
// and the edit button open the editor in a dialog, with Check, which tries its
// values and records nothing, Save, which saves them, checks the connection and
// closes the dialog, and Remove. ON_MODELS_CHANGE is called after a change that
// may change the models anyone can use. While one may not add one's own, Add
// connection is left out and the card says so, and with none to show, there is
// nothing, null.

import { api } from "../api.js";
import {
  capability, checkError, checkResult, connectionProtocol, modelSettings, outcome, protocolName, reported, windowHint,
} from "../describe.js";
import { h, icon } from "../dom.js";
import { failure, refusal } from "../messages.js";
import { bandSlot, busy, confirmDialog, dialog, field, noteSlot } from "../ui.js";

const CAPABILITIES = [["chat", "Chats"], ["images", "Reads images"], ["speech", "Transcribes"]];
let editors = 0;
let fields = 0;

function actions(...children) {
  return h("div", { class: "section-actions" }, ...children);
}

export async function connectionsTab(onModelsChange, scope = "admin") {
  const listing = (path = "") => `${scope}/connections${path}`;
  const own = scope === "own";
  const defaults = await api("GET", listing("/defaults"));
  let connections = await api("GET", listing());
  const closed = own && !defaults.open;
  if (closed && connections.length === 0) return null;
  let chosen = connections[0]?.connection_id ?? null;
  const band = bandSlot();
  const list = h("ul", { class: "connections" });
  const modelsSlot = h("div", { class: "connection-models" });

  const drawList = () => {
    list.replaceChildren(...(connections.length ? connections.map(item) : [h("li", { class: "quiet" }, "No connections yet.")]));
  };
  // Shows the connection ID chosen and its models, with what Find out found,
  // OUTCOMES, when given.
  const show = async (id, outcomes = null) => {
    chosen = id;
    drawList();
    const connection = connections.find((c) => c.connection_id === id) || null;
    const listed = connection ? await models(connection, outcomes) : null;
    modelsSlot.replaceChildren(...(listed ? [listed] : []));
  };
  // Reads the connections again and shows ID, or the first when ID is null.
  const reread = async (id) => {
    connections = await api("GET", listing());
    await show(id ?? connections[0]?.connection_id ?? null);
    onModelsChange();
  };

  function item(connection) {
    const result = checkResult(connection);
    const here = connection.connection_id === chosen;
    return h("li", { class: "connection-item" }, h("button", {
      type: "button", class: here ? "connection chosen" : "connection", "aria-pressed": String(here),
      onclick: () => show(connection.connection_id),
    },
    h("span", { class: "connection-name" }, connection.name, connection.has_key ? icon("key", "A key is saved") : null),
    h("span", { class: "connection-url" }, connection.base_url),
    h("span", { class: "connection-facts" }, h("span", {}, connectionProtocol(connection)),
      h("span", { class: result.failed ? "chip chip-failed" : "chip" }, result.text))),
    h("button", {
      type: "button", class: "button button-icon button-small button-quiet connection-edit",
      "aria-label": `Edit: ${connection.name}`, title: "Edit", onclick: () => edit(connection),
    }, icon("pencil")));
  }

  // Opens the editor of CONNECTION, or of a new one when it is null, in a
  // dialog, which closes once the connection is saved or removed and the
  // connections are read again.
  async function edit(connection) {
    const id = `editor-${++editors}`;
    const inner = bandSlot();
    const name = field("Name", { maxlength: "100" });
    name.input.value = connection?.name ?? "";
    const url = field("Base URL", { type: "url", spellcheck: "false", autocapitalize: "none", placeholder: "http://server.lan:8080/v1" });
    url.input.value = connection?.base_url ?? "";
    const protocol = h("select", { id: `${id}-protocol`, class: "input" },
      h("option", { value: "" }, connection?.detected_protocol && !connection.protocol
        ? `Detect (found ${protocolName(connection.detected_protocol)})` : "Detect"),
      h("option", { value: "openai", selected: connection?.protocol === "openai" }, "OpenAI-compatible"),
      h("option", { value: "ollama", selected: connection?.protocol === "ollama" }, "Ollama"));
    const key = field("Key", { type: "password", autocomplete: "off", spellcheck: "false" },
      connection?.has_key ? "A key is saved; a key typed here replaces it." : "Leave it empty for a server that needs none.");
    let removeKey = false;
    const forget = connection?.has_key ? h("label", { class: "choice" },
      h("input", { type: "checkbox", onchange: (event) => { removeKey = event.target.checked; } }), "Remove the saved key") : null;
    const connect = field("Connect timeout, seconds", { type: "number", min: "1", step: "1" });
    connect.input.value = String(connection?.connect_timeout ?? defaults.connect_timeout);
    const answer = field("Answer timeout, seconds", { type: "number", min: "1", step: "1" });
    answer.input.value = String(connection?.answer_timeout ?? defaults.answer_timeout);
    const atATime = field("Requests at a time", { type: "number", min: "1", step: "1" },
      "Empty sends every request as it comes. A number lets that many through at once; the rest wait their turn, in the order they came.");
    atATime.input.value = connection?.requests_at_a_time == null ? "" : String(connection.requests_at_a_time);
    const result = h("div", { class: "check-result", "aria-live": "polite" });
    const values = () => ({
      name: name.input.value.trim(), base_url: url.input.value.trim(), protocol: protocol.value || null,
      connect_timeout: Number(connect.input.value), answer_timeout: Number(answer.input.value),
      requests_at_a_time: atATime.input.value.trim() === "" ? null : Number(atATime.input.value),
    });

    const check = h("button", {
      type: "button", class: "button",
      onclick: () => busy(check, async () => {
        inner.clear();
        result.replaceChildren();
        try {
          const tried = values();
          const found = await api("POST", listing("/try"), {
            ...tried, api_key: key.input.value || null, connection_id: connection?.connection_id ?? null,
          });
          result.replaceChildren(found.error
            ? h("p", { class: "band" }, icon("alert-triangle"), h("span", {}, checkError(found.error)))
            : h("p", {}, icon("circle-check"), ` ${protocolName(found.detected || tried.protocol)}, `,
              `${found.models.length} ${found.models.length === 1 ? "model" : "models"}: `,
              found.models.map((model) => model.name).join(", ") || "none"));
        } catch (error) {
          inner.show(refusal(error.key));
        }
      }),
    }, icon("refresh"), "Check");

    let saveButton = null;
    const save = () => busy(saveButton, async () => {
      inner.clear();
      try {
        let target = connection?.connection_id;
        if (target === undefined) {
          target = (await api("POST", listing(), { ...values(), api_key: key.input.value || null })).connection_id;
        } else {
          await api("PUT", `connections/${target}`, values());
          if (key.input.value || removeKey) {
            await api("PUT", `connections/${target}/key`, { api_key: removeKey ? null : key.input.value });
          }
        }
        await api("POST", `connections/${target}/check`);
        await reread(target);
        return true;
      } catch (error) {
        inner.show(refusal(error.key));
        return undefined;
      }
    });

    let removeButton = null;
    const remove = async () => {
      const sure = await confirmDialog({
        title: "Remove this connection?", icon: "trash", action: "Remove",
        lines: [h("strong", {}, connection.name),
          own ? "Its models leave your list. Conversations keep their messages, and can go on with another model."
            : "Its models disappear for everyone. Conversations keep their messages, and can go on with another model."],
      });
      if (!sure) return undefined;
      return busy(removeButton, async () => {
        inner.clear();
        try {
          await api("DELETE", `connections/${connection.connection_id}`);
          await reread(null);
          return true;
        } catch (error) {
          inner.show(refusal(error.key));
          return undefined;
        }
      });
    };

    await dialog({
      title: connection ? connection.name : "A new connection", icon: "server", focus: name.input,
      content: [name.el, url.el,
        h("div", { class: "field" }, h("label", { for: `${id}-protocol` }, "Protocol"), protocol),
        key.el, forget,
        h("div", { class: "fields-row fields-row-even" }, connect.el, answer.el),
        atATime.el, actions(check), result, inner.el],
      actions: [
        ...(connection ? [{ label: "Remove", kind: "danger", bind: (button) => { removeButton = button; }, press: remove }] : []),
        { label: "Save", kind: "main", bind: (button) => { saveButton = button; }, press: save },
      ],
    });
  }

  async function models(connection, outcomes) {
    const inner = bandSlot();
    const note = noteSlot();
    const found = await api("GET", `connections/${connection.connection_id}/models`);
    const card = (...children) => h("section", { class: "card settings-section models" },
      h("h2", {}, `Models of ${connection.name}`), ...children);
    if (found.length === 0) return card(h("p", { class: "quiet" }, "No models found yet. Check the connection."));

    // Finds out what MODEL can do, or every model when MODEL is null, after
    // asking, with the guess the window search starts from, every Find out
    // button disabled while it runs, and PRESSED marked busy.
    const finders = [];
    const findOut = async (model, pressed) => {
      const guess = field("Guess for the window", { type: "number", min: "1", step: "1", inputmode: "numeric" },
        "In tokens. The search for a window starts from it.");
      guess.input.value = "4096";
      const problem = h("p", { class: "hint problem", role: "alert" });
      const chosen = await dialog({
        title: model ? `Find out what ${model.name} can do?` : "Find out what these models can do?", icon: "server",
        content: [
          h("p", {}, (model
            ? "For this model, LMconman tests what its server does not report and is not set here, again where it "
              + "was tested before: "
            : "For each model, LMconman tests what nothing says yet: ")
            + "whether it chats, by asking for a reply one token long; whether it reads images, by asking the "
            + "color of two plain pictures; and, on an OpenAI-compatible server, whether it transcribes, by "
            + "sending a short recording of speech, whose transcript must have at least half of its words, and "
            + "its window, where nothing gives it, by sending longer and shorter prompts from the guess below until "
            + "the longest it takes is found. What it finds is recorded as tested: yes, no when the server refuses or "
            + "the model answers wrongly, or the window."),
          guess.el, problem,
          h("p", { class: "warning" }, icon("alert-triangle"),
            h("span", {}, "Each test loads the model on its server, which can push out a model someone is using.")),
        ],
        actions: [{
          label: "Find out", kind: "main",
          press: () => {
            const number = Number(guess.input.value.trim());
            if (!(Number.isInteger(number) && number > 0)) {
              problem.textContent = refusal("guess_invalid");
              guess.input.focus();
              return undefined;
            }
            return number;
          },
        }],
      });
      if (!chosen) return;
      for (const button of finders) button.disabled = true;
      pressed.setAttribute("aria-busy", "true");
      inner.clear();
      await saving;
      try {
        const answer = await api("POST", `connections/${connection.connection_id}/find-out`,
          model ? { model_id: model.model_id, guess: chosen } : { guess: chosen });
        connections = await api("GET", listing());
        await show(connection.connection_id, answer.tests);
        onModelsChange();
      } catch (error) {
        inner.show(refusal(error.key));
        for (const button of finders) button.disabled = false;
        pressed.removeAttribute("aria-busy");
      }
    };
    const finder = (model) => {
      const button = h("button", {
        type: "button", class: "button button-small",
        "aria-label": model ? `Find out: ${model.name}` : null,
        onclick: () => findOut(model, button),
      }, model ? "Find out" : "Find out all");
      finders.push(button);
      return button;
    };
    const findings = outcomes === null ? null : h("div", { class: "findings", role: "status" },
      outcomes.length === 0
        ? h("p", { class: "quiet" }, "Nothing was left to find out.")
        : h("ul", {}, outcomes.map((test) => h("li", { class: test.succeeded ? "found" : "not-found" },
          icon(test.succeeded ? "circle-check" : "circle-x"), h("span", {}, outcome(test)),
          test.succeeded ? null : h("span", { class: "quiet" }, failure(test.answer))))));

    // Each change is sent after the one before it is stored, and built on it,
    // since the endpoint takes all four values at once.
    let saving = Promise.resolve();
    const change = (model, settings) => {
      saving = saving.then(async () => {
        inner.clear();
        try {
          const sent = modelSettings(model, settings);
          await api("PUT", `models/${model.model_id}`, sent);
          Object.assign(model, { set_chat: sent.chat, set_images: sent.images, set_speech: sent.speech, set_context: sent.context });
          note.show(`${model.name} is saved.`);
          onModelsChange();
        } catch (error) {
          inner.show(refusal(error.key));
        }
      });
      return saving;
    };
    // Turns MODEL on or off, after the changes before it are stored.
    const turn = (model, on, row) => {
      saving = saving.then(async () => {
        inner.clear();
        try {
          await api("PUT", `models/${model.model_id}/enabled`, { enabled: on });
          model.enabled = on;
          row.classList.toggle("model-off", !on);
          note.show(`${model.name} is ${on ? "on" : "off"}.`);
          onModelsChange();
        } catch (error) {
          inner.show(refusal(error.key));
        }
      });
      return saving;
    };
    // Removes MODEL, after asking.
    const removeModel = async (model) => {
      const sure = await dialog({
        title: "Remove this model?", icon: "trash",
        content: [h("p", {}, h("strong", {}, model.name)),
          h("p", {}, "It leaves everyone's lists, with what is set and found out here. Conversations that use it keep "
            + "their messages, and go on with another model. A check of the connection, or Refresh all, brings it "
            + "back, as new, while its server lists it.")],
        actions: [{ label: "Remove", kind: "danger", press: () => true }],
      });
      if (!sure) return;
      inner.clear();
      await saving;
      try {
        await api("DELETE", `models/${model.model_id}`);
        connections = await api("GET", listing());
        await show(connection.connection_id);
        onModelsChange();
      } catch (error) {
        inner.show(refusal(error.key));
      }
    };
    const remover = (model) => h("button", {
      type: "button", class: "button button-small", "aria-label": `Remove: ${model.name}`, onclick: () => removeModel(model),
    }, "Remove");
    // MODEL's menu for NAME, one of CAPABILITIES, labeled LABEL.
    const menu = (model, name, label) => {
      const { chosen: set, server, tested } = capability(model, name);
      const choice = h("select", { class: "input input-small", "aria-label": `${label}: ${model.name}` },
        h("option", { value: "server", selected: set === "server" }, reported(server, tested)),
        h("option", { value: "yes", selected: set === "yes" }, "Yes"),
        h("option", { value: "no", selected: set === "no" }, "No"));
      choice.addEventListener("change", () => change(model, { [name]: choice.value === "server" ? null : choice.value === "yes" }));
      return choice;
    };
    // MODEL's On, which turns it on and off and marks ROW, its row in the table.
    const onBox = (model, row) => {
      const on = h("input", { type: "checkbox", checked: model.enabled, "aria-label": `On: ${model.name}` });
      on.addEventListener("change", () => turn(model, on.checked, row));
      return on;
    };

    // Each model's row in the table, and its row in the list a phone shows in
    // place of the table, by model id.
    const rows = new Map();
    const items = new Map();
    const row = (model) => {
      const tr = h("tr", { class: model.enabled ? null : "model-off" });
      tr.append(h("td", { class: "model-on" }, onBox(model, tr)),
        h("th", { scope: "row" }, model.name, model.present ? null : h("span", { class: "quiet" }, " (not found at the last check)")),
        ...CAPABILITIES.map(([name, label]) => h("td", {}, menu(model, name, label))),
        h("td", {}, windowField(model)),
        h("td", { class: "model-find" }, model.present ? finder(model) : null, remover(model)));
      rows.set(model.model_id, tr);
      return tr;
    };
    const item = (model) => {
      const li = h("li", {}, h("button", { type: "button", class: "model-open", onclick: () => details(model) },
        h("span", { class: "model-open-name" }, model.name),
        model.present ? null : h("span", { class: "quiet" }, "not found at the last check"),
        model.enabled ? null : h("span", { class: "chip" }, "Off")));
      items.set(model.model_id, li);
      return li;
    };

    // MODEL's settings in a dialog, opened from its row in the list: On, its
    // menus and its window, each saved as it changes, and Find out and Remove,
    // which close the dialog first. Once it closes, both of the model's rows are
    // drawn again from what was saved.
    const details = async (model) => {
      const labeled = (label, control) => {
        control.id = `model-field-${++fields}`;
        return h("div", { class: "field" }, h("label", { for: control.id }, label), control);
      };
      const chosen = await dialog({
        title: model.name, icon: "server", cancel: "Close",
        content: [
          h("label", { class: "choice" }, onBox(model, rows.get(model.model_id)), "On"),
          ...CAPABILITIES.map(([name, label]) => labeled(label, menu(model, name, label))),
          labeled("Window", windowField(model)),
          model.present ? null : h("p", { class: "quiet" }, "Not found at the last check."),
        ],
        actions: [
          ...(model.present ? [{ label: "Find out", kind: "plain", press: () => "find" }] : []),
          { label: "Remove", kind: "danger", press: () => "remove" },
        ],
      });
      if (chosen === "find") {
        await findOut(model, items.get(model.model_id).querySelector("button"));
        return;
      }
      if (chosen === "remove") {
        await removeModel(model);
        return;
      }
      await saving;
      rows.get(model.model_id).replaceWith(row(model));
      items.get(model.model_id).replaceWith(item(model));
    };
    const windowField = (model) => {
      const tokens = h("input", {
        class: "input input-small", type: "number", min: "1", step: "1", "aria-label": `Window: ${model.name}`,
        placeholder: windowHint(model),
      });
      tokens.value = model.set_context ?? "";
      tokens.addEventListener("change", () => change(model, { context: tokens.value.trim() ? Number(tokens.value) : null }));
      return tokens;
    };
    const present = found.some((model) => model.present);
    return card(
      h("p", { class: "hint" }, "What each model can do, and its window in tokens, as its server reports them, unless set here. "
        + "Find out tests what the server does not report. A model that is off is in no one's list."),
      inner.el, note.el,
      h("div", { class: "table-scroll" }, h("table", { class: "model-table" },
        h("thead", {}, h("tr", {}, h("th", { scope: "col", class: "model-on" }, "On"), h("th", { scope: "col" }, "Model"),
          CAPABILITIES.map(([, label]) => h("th", { scope: "col" }, label)), h("th", { scope: "col" }, "Window"),
          h("th", { scope: "col", class: "model-find" }, present ? finder(null) : null))),
        h("tbody", {}, found.map(row)))),
      h("div", { class: "model-list" }, present ? h("div", { class: "model-list-bar" }, finder(null)) : null,
        h("ul", {}, found.map(item))),
      findings);
  }

  const refresh = h("button", {
    type: "button", class: "button",
    onclick: () => busy(refresh, async () => {
      band.clear();
      try {
        connections = await api("POST", listing("/check-all"));
        await show(chosen);
        onModelsChange();
      } catch (error) {
        band.show(refusal(error.key));
      }
    }),
  }, icon("refresh"), "Refresh all");
  const add = closed ? null
    : h("button", { type: "button", class: "button", onclick: () => edit(null) }, icon("plus"), "Add connection");

  await show(chosen);
  return h("div", { class: "connections-tab" },
    h("section", { class: "card settings-section connections-card" },
      h("h2", {}, own ? "Personal Connections" : "Connections"),
      own ? h("p", { class: "hint" }, closed
        ? "Your administrator has turned off adding servers of your own. The ones you have still work."
        : "Servers of your own, which only you see and use. Their models join the household's in your list.") : null,
      h("div", { class: "connections-bar" }, refresh, add),
      band.el, list),
    modelsSlot);
}
