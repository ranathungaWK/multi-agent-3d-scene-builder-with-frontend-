/** The start page: describe a scene, and find earlier ones. */

import { api } from "./api.js";
import { fill, h, icon, tell } from "./dom.js";
import { drawGrain } from "./grain.js";
import { openSettings } from "./settings.js";
import { partsOf, photograph } from "./studio.js";
import { Viewer } from "./viewer.js";
import { FAULTS, SETUPS, STATUS, short, title } from "./words.js";

export async function homePage() {
  const [runs, examples, status] = await Promise.all([api.runs(), api.examples(), api.status()]);
  let editOf = null, viewer = null, shown = "";

  const text = h("textarea", { id: "prompt", rows: 2, maxLength: 2000, ariaLabel: "Describe your scene", placeholder: "A round table with a mug on it, and a cat sitting beside the table", oninput: ready });
  const build = h("button", { className: "button", id: "build", disabled: true }, "Build", icon("up"));
  const choice = (id, words, none) => h("select", { id }, none && h("option", { value: "" }, none), Object.entries(words).map(([value, label]) => h("option", { value }, label)));
  const field = (label, control, hint) => h("label", { className: "field" }, h("span", {}, label), control, h("span", { className: "dim" }, hint));
  const setup = choice("setup", SETUPS);
  const fault = choice("fault", FAULTS, "None");
  const cost = h("input", { id: "max-cost", type: "number", min: 0.001, max: 5, step: 0.001, value: status.limits.cost_usd });
  const steps = h("input", { id: "max-steps", type: "number", min: 1, max: 200, step: 1, value: status.limits.steps });
  const name = h("input", { id: "scene-name", maxLength: 80, pattern: "[a-z0-9][a-z0-9_\\-]*", placeholder: "Chosen for you", autocomplete: "off", spellcheck: false });
  const options = h("div", { className: "options", id: "options", hidden: true },
    field("Who builds it", setup, "The full team also checks pictures of the result."),
    field("Spending limit, US dollars", cost, "The run stops when it is reached."),
    field("Step limit", steps, "Each agent turn is one step."),
    field("Scene name", name, "Small letters, digits, _ and -"),
    field("Break it on purpose", fault, "Shows how a fault is found and repaired."));
  const made = (e) => runs.find((r) => r.status === "passed" && !r.fault && (r.edit || r.prompt) === e.text);
  const list = h("div", { className: "examples", id: "examples", role: "group", ariaLabel: "Examples", hidden: true }, examples.map((e) => {
    const known = made(e);
    const words = e.edit_of ? "Change the living room" : known ? title(known) : short(e.text);
    return h("button", { type: "button", title: e.text, onclick: () => use(e) }, words);
  }));
  const toggle = (label, target) => h("button", { type: "button", className: label === "Options" ? "chip" : "text-button", ariaExpanded: "false", "aria-controls": target.id, onclick: (e) => open(e.target, target) }, label);
  const editing = h("p", { className: "notice", hidden: true });

  function open(button, target, on = target.hidden) {
    target.hidden = !on;
    button.ariaExpanded = String(on);
  }
  function ready() { build.disabled = !text.value.trim(); }
  function use(example) {
    text.value = example.text;
    setEdit(example.edit_of);
    if (made(example)) present(made(example));
    ready();
    text.focus();
  }
  function setEdit(target) {
    editOf = target || null;
    editing.hidden = !editOf;
    fill(editing, editOf && h("span", {}, "This changes the scene ", h("b", {}, editOf), ". "), editOf && h("button", { type: "button", className: "text-button", onclick: () => setEdit(null) }, "Build a new scene instead"));
  }
  async function send(event) {
    event.preventDefault();
    if (!text.value.trim()) return;
    build.disabled = true;
    try {
      const { name: made } = await api.start({
        prompt: text.value, edit_of: editOf, setup: setup.value, fault: fault.value || null, name: name.value.trim() || null,
        max_cost: cost.valueAsNumber || null, max_steps: steps.valueAsNumber || null,
      });
      location.hash = `#/scenes/${made}`;
    } catch (error) {
      tell(error.message);
      ready();
    }
  }

  const optionButton = toggle("Options", options);
  const form = h("form", { className: "request", onsubmit: send },
    h("div", { className: "composer" }, text, h("div", { className: "row" }, optionButton), options),
    h("div", { className: "row" }, build, toggle("Try an example", list)));
  text.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });

  // The model beside the text: the newest finished scene, or the one that belongs to the chosen example.
  const canvas = h("canvas", { tabIndex: 0, ariaLabel: "A finished scene in 3D. Drag or use the arrow keys to turn it." });
  const caption = h("a", { className: "caption", hidden: true });
  const picks = runs.filter((r) => r.status === "passed" && !r.fault).slice(0, 5);
  const two = (n) => String(n).padStart(2, "0");
  const dots = h("div", { className: "dots", role: "group", ariaLabel: "Finished scenes", hidden: picks.length < 2 }, h("span", { ariaHidden: "true" }, "01"),
    picks.map((r) => h("button", { type: "button", ariaLabel: `Show ${title(r)}`, title: title(r), onclick: () => present(r) })), h("span", { ariaHidden: "true" }, two(picks.length)));
  const show = h("section", { className: "show", ariaLabel: "A finished scene" }, h("p", { className: "ghost", ariaHidden: "true" }, "scene", h("br"), "builder"), canvas, dots);
  async function present(run) {
    if (!viewer || shown === run.name) return;
    shown = run.name;
    dots.querySelectorAll("button").forEach((b, i) => { b.ariaPressed = String(picks[i] === run); });
    try {
      const parts = partsOf(await api.run(run.name));
      if (shown !== run.name || !viewer) return;
      viewer.view = "corner";
      await viewer.show(parts);
      viewer.turn();
      canvas.classList.add("on");
      caption.href = `#/scenes/${run.name}`;
      caption.hidden = false;
      const small = h("img", { alt: "", hidden: true });
      fill(caption, h("span", { className: "thumb" }, small), h("span", {}, h("b", {}, title(run)), h("br"), "Open the finished scene"));
      const src = await photograph(run, () => small.isConnected);
      if (src) { small.src = src; small.hidden = false; }
    } catch { /* The page works without this model. */ }
  }

  const grid = h("div", { className: "grid" });
  const seen = new IntersectionObserver((entries) => entries.forEach((e) => {
    e.target.near = e.isIntersecting;
    if (e.isIntersecting) e.target.load?.();
  }), { rootMargin: "300px" });
  const draw = (find = "") => {
    const words = find.toLowerCase();
    const found = runs.filter((r) => `${title(r)} ${r.prompt} ${r.edit || ""} ${r.name}`.toLowerCase().includes(words));
    found.sort((a, b) => !!a.fault - !!b.fault); // Fault tests come last.
    seen.disconnect();
    fill(grid, found.length ? found.map((r) => tile(r, seen)) : h("p", { className: "dim empty" }, runs.length ? "No scene matches these words." : "Your scenes will appear here."));
  };
  draw();

  const grain = h("canvas", { className: "grain", ariaHidden: "true" });
  const view = h("div", {},
    h("div", { className: "opening" }, grain,
      h("section", { className: "start" },
        h("p", { className: "eyebrow" }, "[Plain words in, solid object out]"),
        h("h1", {}, "Describe it once,", h("br"), "hold it in your hand"),
        form, list, editing,
        !status.key && h("p", { className: "notice" }, "Add your OpenRouter key before you build. ", h("button", { type: "button", className: "text-button", onclick: () => openSettings().catch((e) => tell(e.message)) }, "Show me how")),
        caption),
      show,
      h("button", { type: "button", className: "more", onclick: () => view.querySelector(".library").scrollIntoView() }, icon("play"), "Scroll to your scenes")),
    h("section", { className: "library" },
      h("div", { className: "library-head" }, h("h2", {}, "Your scenes"), h("input", { className: "search", id: "search", type: "search", placeholder: "Search", ariaLabel: "Search scenes", oninput: (e) => draw(e.target.value) })),
      grid));
  const timer = setInterval(async () => {
    if (document.hidden || !runs.some((r) => r.status === "working")) return;
    const fresh = await api.runs().catch(() => null);
    if (fresh) { runs.splice(0, runs.length, ...fresh); draw(document.getElementById("search")?.value); }
  }, 4000);
  return {
    view, place: "home",
    ready() {
      drawGrain(grain);
      const best = picks[0];
      show.hidden = !best;
      if (!best) return;
      try { viewer = new Viewer(canvas, { turns: true }); } catch { show.hidden = true; return; }
      present(best);
    },
    leave() { clearInterval(timer); seen.disconnect(); viewer?.close(); viewer = null; },
  };
}

function tile(run, seen) {
  const bad = run.status === "incomplete" || run.status === "not_started";
  const picture = h("img", { alt: "", hidden: true });
  const frame = h("div", { className: "frame" }, picture, !run.picture && h("span", { className: "small" }, run.status === "working" ? "Building" : "No picture"));
  if (run.picture) {
    seen.observe(frame);
    frame.load = async () => {
      frame.load = null;
      const src = await photograph(run, () => frame.isConnected);
      if (src) { picture.src = src; picture.hidden = false; }
    };
  }
  return h("a", { className: "tile", href: `#/scenes/${run.name}` }, frame,
    h("h3", {}, title(run)),
    h("p", { className: `state ${bad ? "bad" : run.status === "passed" ? "good" : "dim"}` }, h("span", {}, bad ? icon("alert") : run.status === "passed" && icon("check"), STATUS[run.status])),
    h("p", { className: "dim small" }, run.fault ? `Fault test: ${FAULTS[run.fault].toLowerCase()}` : run.edit || run.prompt));
}
