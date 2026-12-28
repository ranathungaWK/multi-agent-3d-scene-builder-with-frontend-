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

const ICONS = {
  check: "M5 12.5l4.5 4.5L19 7.5", alert: "M12 7.5v5.500M12 16.300v.1M12 21.500a9.500 9.500 0 1 0 0-19 9.500 9.500 0 0 0 0 19z", pause: "M9.5 8v8M14.5 8v8", up: "M12 19V5.5M6 11l6-6 6 6",
  eye: "M2.5 12S6 5.5 12 5.5 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12zM12 14.700a2.700 2.700 0 1 0 0-5.400 2.700 2.700 0 0 0 0 5.400z",
  hidden: "M4 4l16 16M9.500 5.900A9 9 0 0 1 12 5.500c6 0 9.500 6.500 9.500 6.500a17 17 0 0 1-2.700 3.400M6.300 7.700A17 17 0 0 0 2.500 12S6 18.500 12 18.500a9 9 0 0 0 4-1",
  down: "M12 4.500V16M6.500 11l5.500 5.500 5.500-5.500M5 20h14", play: "M12 4v9M8.500 10l3.500 3.500 3.500-3.500M7 20h10", close: "M6 6l12 12M18 6L6 18",
};

/** A line drawing in the colour of the text around it. */
export function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("icon");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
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
    h("div", { className: "sheet-head" }, h("h3", {}, title), h("button", { type: "button", className: "round-button", ariaLabel: "Close", onclick: close }, icon("close"))),
    h("img", { src, alt: title }));
  document.body.append(box);
  box.showModal();
}
