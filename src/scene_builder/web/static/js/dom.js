/** Small helpers to build the page. All text is set as text, never as HTML, so AI output can never become code. */

export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "style") Object.assign(el.style, value);
    else if (key in el && key !== "list" && key !== "form") el[key] = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

/** Replaces the content, and keeps the keyboard focus on the element with the same id. */
export function fill(el, ...children) {
  const id = el.contains(document.activeElement) && document.activeElement.id;
  el.replaceChildren(...children.flat(Infinity).filter(Boolean));
  if (id) document.getElementById(id)?.focus();
}

let timer;
export function tell(text) {
  const box = document.getElementById("message");
  box.textContent = text;
  box.classList.add("on");
  clearTimeout(timer);
  timer = setTimeout(() => box.classList.remove("on"), 6000);
}

export function showPicture(src, title) {
  const close = () => box.close();
  const box = h("dialog", { className: "picture", ariaLabel: title, onclose: () => box.remove(), onclick: (e) => e.target === box && close() },
    h("div", { className: "sheet-head" }, h("h3", {}, title), h("button", { type: "button", className: "text-button", onclick: close }, "Close")),
    h("img", { src, alt: title }));
  document.body.append(box);
  box.showModal();
}
