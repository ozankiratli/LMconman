// How one's files are filtered and put in words: in profile settings' Files
// tab, and in the dialog that deletes a conversation. A file is a row of
// GET api/files, whose "messages" is how many messages it is attached to.

import { size } from "./media.js";

const unused = (file) => file.kind === "image" && file.messages === 0;

// The tab's filters, in order. Only images are attached to messages, so the
// last keeps images alone.
export const FILTERS = [
  { key: "all", label: "All", keeps: () => true, none: "You have no files yet." },
  { key: "images", label: "Images", keeps: (file) => file.kind === "image", none: "You have no images." },
  { key: "audio", label: "Audio", keeps: (file) => file.kind === "audio", none: "You have no audio." },
  { key: "transcripts", label: "Transcripts", keeps: (file) => file.kind === "transcript", none: "You have no transcripts." },
  { key: "unused", label: "Not used in a chat", keeps: unused, none: "Every image is used in a chat." },
];

const KINDS = { image: "Image", audio: "Audio", transcript: "Transcript" };

export function kindName(file) {
  return KINDS[file.kind] || "File";
}

function counted(count, one) {
  return `${count} ${one}${count === 1 ? "" : "s"}`;
}

// How many FILES there are, and their size together: "3 files, 1.2 MB".
export function total(files) {
  return `${counted(files.length, "file")}, ${size(files.reduce((sum, file) => sum + file.size, 0))}`;
}

// Where an image is used; null for a file of another kind, which no message
// holds.
export function use(file) {
  if (file.kind !== "image") return null;
  return file.messages === 0 ? "not used in a chat" : `in ${counted(file.messages, "message")}`;
}

// What deleting FILES takes from messages, or null when none is in one.
export function loss(files) {
  const used = files.filter((file) => file.messages > 0);
  if (used.length === 0) return null;
  if (files.length === 1) return `It is ${use(files[0])}, which will no longer show it.`;
  return used.length === 1 ? "One of them is used in messages, which will no longer show it."
    : `${used.length} of them are used in messages, which will no longer show them.`;
}

// The offer to delete FILES, those only the conversation being deleted uses,
// along with it.
export function offer(files) {
  const noun = files.every((file) => file.kind === "image") ? "image" : "file";
  const bytes = size(files.reduce((sum, file) => sum + file.size, 0));
  return `Also delete its ${files.length === 1 ? noun : counted(files.length, noun)} (${bytes})`;
}
