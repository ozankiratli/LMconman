// The events of a streamed reply, as the backend sends them: blocks of
// "event:" and "data:" lines, each ended by a blank line, the data JSON.

// A reader of the stream: push() takes the next piece of its text and gives
// the events that piece completes, as { event, data }; a block cut short
// waits for the next piece. A block whose data is not JSON is left out.
export function eventReader() {
  let buffer = "";
  return {
    push(text) {
      buffer += text;
      const events = [];
      let end = buffer.indexOf("\n\n");
      while (end !== -1) {
        const found = eventOf(buffer.slice(0, end));
        if (found) events.push(found);
        buffer = buffer.slice(end + 2);
        end = buffer.indexOf("\n\n");
      }
      return events;
    },
  };
}

function eventOf(block) {
  let name = "message";
  const data = [];
  for (const line of block.split("\n")) {
    if (line.startsWith(":")) continue;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") name = value;
    else if (field === "data") data.push(value);
  }
  if (data.length === 0) return null;
  try {
    return { event: name, data: JSON.parse(data.join("\n")) };
  } catch {
    return null;
  }
}
