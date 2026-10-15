// The images attached to the message being written: converted to PNG in the
// browser when they are not PNG, JPEG or GIF, uploaded to one's own files, and
// shown as chips with a thumbnail and a button that removes them. Removing an
// image uploaded for this message deletes its file; an image an earlier
// message holds, attached again to edit that message, is only let go.

import { ApiError, api, upload } from "../api.js";
import { h, icon } from "../dom.js";
import { IMAGE_TYPES, renamed } from "../media.js";

// FILE as the backend takes it: itself, or drawn and saved as PNG.
async function converted(file) {
  if (IMAGE_TYPES.includes(file.type)) return file;
  let bitmap;
  try {
    bitmap = await createImageBitmap(file);
  } catch {
    throw new ApiError(415, { error: "image_unreadable" });
  }
  const canvas = document.createElement("canvas");
  canvas.width = bitmap.width;
  canvas.height = bitmap.height;
  canvas.getContext("2d").drawImage(bitmap, 0, 0);
  bitmap.close();
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  if (!blob) throw new ApiError(415, { error: "image_unreadable" });
  return new File([blob], renamed(file.name, "png"), { type: "image/png" });
}

// The attachments' list; ON_CHANGE is called when it changes, ON_ERROR with
// what refused an image.
export function attachments({ onChange, onError }) {
  const list = h("ul", { class: "attachments", "aria-label": "Attached images", hidden: true });
  // Each { file_id, name, url, local, owned, uploading, el }: LOCAL when URL
  // is the browser's own copy, OWNED when its file was uploaded here.
  const items = [];

  function draw() {
    list.hidden = items.length === 0;
    list.replaceChildren(...items.map((item) => item.el));
    onChange();
  }

  function chip(item) {
    item.el = h("li", { class: "attachment", "aria-busy": item.uploading ? "true" : null },
      h("img", { class: "attachment-thumb", src: item.url, alt: "" }),
      h("span", { class: "attachment-name", title: item.name }, item.name),
      h("button", {
        type: "button", class: "button button-icon button-quiet button-small", "aria-label": `Remove ${item.name}`,
        title: "Remove", onclick: () => remove(item),
      }, icon("x")));
  }

  function forget(item, deleting) {
    if (item.local) URL.revokeObjectURL(item.url);
    if (deleting && item.owned && item.file_id !== null) api("DELETE", `files/${item.file_id}`).catch(() => {});
  }

  function remove(item) {
    const at = items.indexOf(item);
    if (at === -1) return;
    items.splice(at, 1);
    forget(item, true);
    draw();
  }

  async function add(files) {
    for (const file of files) {
      const item = { file_id: null, name: file.name || "image", url: URL.createObjectURL(file), local: true, owned: true, uploading: true };
      chip(item);
      items.push(item);
      draw();
      try {
        const image = await converted(file);
        const stored = await upload(`files?name=${encodeURIComponent(image.name)}`, image);
        item.file_id = stored.file_id;
        item.name = stored.name;
      } catch (error) {
        remove(item);
        onError(error);
        continue;
      }
      item.uploading = false;
      if (!items.includes(item)) {
        forget(item, true);
        continue;
      }
      chip(item);
      draw();
    }
  }

  return {
    el: list,
    add,
    ids: () => items.filter((item) => item.file_id !== null).map((item) => item.file_id),
    busy: () => items.some((item) => item.uploading),
    // The images as the message being sent shows them until it is stored.
    shown: () => items.filter((item) => item.file_id !== null)
      .map((item) => ({ file_id: item.file_id, kind: "image", name: item.name })),
    // Attaches FILES, an earlier message's images, without uploading them again.
    reuse(files) {
      for (const file of files.filter((f) => f.kind === "image")) {
        const item = { file_id: file.file_id, name: file.name, url: `api/files/${file.file_id}`, local: false, owned: false, uploading: false };
        chip(item);
        items.push(item);
      }
      draw();
    },
    // Lets every image go: when SENT, their message holds them; otherwise the
    // files uploaded here are deleted.
    clear(sent) {
      for (const item of items.splice(0)) forget(item, !sent);
      draw();
    },
  };
}
