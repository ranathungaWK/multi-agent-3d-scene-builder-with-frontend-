/** The start page: describe a scene, and find earlier ones. */

import { api, fileUrl } from "./api.js";
import { fill, h, tell } from "./dom.js";
import { openSettings } from "./settings.js";
import { FAULTS, SETUPS, STATUS } from "./words.js";

export async function homePage() {
  const [runs, examples, status] = await Promise.all([api.runs(), api.examples(), api.status()]);
  let editOf = null;

  const text = h("textarea", { id: "prompt", rows: 2, maxLength: 2000, ariaLabel: "Describe your scene", placeholder: "A round table with a mug on it, and a cat sitting beside the table", oninput: ready });
  const build = h("button", { className: "button", id: "build", disabled: true }, "Build scene");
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
  const list = h("div", { className: "examples", id: "examples", hidden: true }, examples.map((e) =>
    h("button", { type: "button", onclick: () => use(e) }, e.text, e.edit_of && h("span", { className: "dim" }, " (changes the living room)"))));
  const toggle = (label, target) => h("button", { type: "button", className: "text-button", ariaExpanded: "false", "aria-controls": target.id, onclick: (e) => open(e.target, target) }, label);
  const editing = h("p", { className: "notice", hidden: true });
  const exampleButton = toggle("Examples", list);

  function open(button, target, on = target.hidden) {
    target.hidden = !on;
    button.ariaExpanded = String(on);
  }
  function ready() { build.disabled = !text.value.trim(); }
  function use(example) {
    text.value = example.text;
    setEdit(example.edit_of);
    open(exampleButton, list, false);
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

  const form = h("form", { className: "composer", onsubmit: send },
    text, h("div", { className: "row" }, toggle("Options", options), exampleButton, build), options);
  text.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });

  const grid = h("div", { className: "grid" });
  const draw = (find = "") => {
    const words = find.toLowerCase();
    const found = runs.filter((r) => `${r.prompt} ${r.edit || ""} ${r.name}`.toLowerCase().includes(words));
    fill(grid, found.length ? found.map(tile) : h("p", { className: "dim empty" }, runs.length ? "No scene matches these words." : "Your scenes will appear here."));
  };
  draw();

  const view = h("div", {},
    h("section", { className: "start" }, h("h1", {}, "What would you like to make?"), form, editing, list,
      !status.key && h("p", { className: "notice" }, "Add your OpenRouter key before you build. ", h("button", { type: "button", className: "text-button", onclick: () => openSettings().catch((e) => tell(e.message)) }, "Show me how"))),
    h("section", { className: "library" },
      h("div", { className: "library-head" }, h("h2", {}, "Scenes"), h("input", { className: "search", id: "search", type: "search", placeholder: "Search", ariaLabel: "Search scenes", oninput: (e) => draw(e.target.value) })),
      grid));
  const timer = setInterval(async () => {
    if (document.hidden || !runs.some((r) => r.status === "working")) return;
    const fresh = await api.runs().catch(() => null);
    if (fresh) { runs.splice(0, runs.length, ...fresh); draw(document.getElementById("search")?.value); }
  }, 4000);
  return { view, leave: () => clearInterval(timer) };
}

function tile(run) {
  const words = run.edit || run.prompt;
  return h("a", { className: "tile", href: `#/scenes/${run.name}` },
    h("div", { className: "frame" }, run.picture ? h("img", { src: `${fileUrl(run.name, run.picture)}?v=${Math.round(run.changed)}`, alt: "", loading: "lazy" }) : h("span", { className: "small" }, "No picture yet")),
    h("p", {}, words),
    h("span", { className: `small ${run.status === "incomplete" || run.status === "not_started" ? "bad" : "dim"}` }, STATUS[run.status]));
}
