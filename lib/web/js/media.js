// What the chat needs to know of images and sound: which models take them,
// which files go up as they are, how a recording is made, and how a size and a
// length read.

// The image types the backend takes; the browser converts any other image to
// PNG before it goes up.
export const IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif"];

// The recording formats tried, in order, of those the backend recognizes.
const RECORDINGS = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];

// Whether MODEL may be sent images: it reads them, or is not known either way.
export function readsImages(model) {
  return Boolean(model) && model.images !== false;
}

// MODELS that transcribe: KNOWN, those known to, and UNKNOWN, those not known
// either way; each in the order given.
export function speechModels(models) {
  return {
    known: models.filter((model) => model.speech === true),
    unknown: models.filter((model) => model.speech === null),
  };
}

// The first recording format SUPPORTED(type) is true for, or "" to leave it to
// the browser.
export function recordingType(supported) {
  return RECORDINGS.find((type) => supported(type)) || "";
}

// A file NAME with its extension changed to EXTENSION, or added.
export function renamed(name, extension) {
  const dot = name.lastIndexOf(".");
  return `${dot > 0 ? name.slice(0, dot) : name || "image"}.${extension}`;
}

// BYTES as 940 B, 12 KB or 3.4 MB.
export function size(bytes) {
  if (bytes < 1000) return `${bytes} B`;
  if (bytes < 1000000) return `${Math.round(bytes / 1000)} KB`;
  return `${(bytes / 1000000).toFixed(1)} MB`;
}

// SECONDS as 0:07 or 12:30.
export function duration(seconds) {
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}
