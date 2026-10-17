// Making the page's elements. Text, from anywhere, is set as text and never
// as markup; nothing here writes innerHTML.

// An element TAG with PROPS and CHILDREN. A prop named on<event> is a
// listener; "class" sets the class; "dataset" sets data- attributes; any
// other prop is an attribute, left out when it is null, undefined or false.
// A child that is not a node is added as text.
export function h(tag, props = {}, ...children) {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") element.className = value;
    else if (key === "dataset") Object.assign(element.dataset, value);
    else if (key.startsWith("on")) element.addEventListener(key.slice(2), value);
    else element.setAttribute(key, value === true ? "" : String(value));
  }
  append(element, children);
  return element;
}

// Adds CHILDREN to ELEMENT, skipping null, undefined and false, and adding
// anything that is not a node as text.
export function append(element, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    element.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return element;
}

// Replaces ELEMENT's children with CHILDREN, added as append adds them.
export function replace(element, ...children) {
  element.replaceChildren();
  return append(element, children);
}

// The icon NAME, drawn in the color of the text around it; hidden from screen
// readers unless LABEL names it.
export function icon(name, label) {
  return h("span", {
    class: `icon icon-${name}`,
    role: label ? "img" : null,
    "aria-label": label || null,
    "aria-hidden": label ? null : "true",
  });
}
