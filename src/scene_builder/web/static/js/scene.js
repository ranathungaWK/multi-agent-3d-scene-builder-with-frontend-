/** The scene page: the 3D view, live progress, all measured results, and changes. */

import { api, fileUrl, partUrl } from "./api.js";
import { fill, h, icon, showPicture, tell } from "./dom.js";
import { partsOf } from "./studio.js";
import { Viewer } from "./viewer.js";
import { FAULTS, SETUPS, STATUS, agentName, money, nice, seconds, size, title } from "./words.js";

const TEAM = ["planner", "cad_modeller", "organic_modeller", "assembler", "visual_critic", "prompt_auditor"];
const TABS = { summary: "Summary", checks: "Checks", steps: "Steps", images: "Images", calls: "Calls" };

export async function scenePage(name) {
  let run = await api.run(name);
  let tab = "summary", picked = null, viewer = null, timer, closed = false, drawn = "", calls = null, joined = false;
  const hidden = new Set(), measured = new Map(); // The plan and the finished object can differ by a few millimetres.

  const canvas = h("canvas", { tabIndex: 0, ariaLabel: "3D view. Drag or use the arrow keys to turn, scroll or use plus and minus to zoom." });
  const stageText = h("div", { className: "stage-text dim" });
  const label = h("p", { className: "picked", role: "status" });
  const sizes = h("div", { className: "sizes", ariaHidden: "true" });
  const live = h("section", { className: "live", ariaLabel: "What happens now" });
  const slider = h("input", { type: "range", id: "cut", min: 0, max: 100, value: 45, ariaLabel: "How far to cut", hidden: true, oninput: () => viewer?.cut(slider.value / 100) });
  const inside = h("button", { type: "button", id: "look-inside", ariaPressed: "false", onclick: () => {
    slider.hidden = !slider.hidden;
    inside.ariaPressed = String(!slider.hidden);
    viewer?.cut(slider.hidden ? 0 : slider.value / 100);
  } }, "Look inside");
  const whole = h("button", { type: "button", id: "final-file", ariaPressed: "false", title: "Shows the joined file that you download", onclick: () => { joined = !joined; if (joined) pick(null); whole.ariaPressed = String(joined); draw3d(); } }, "Final file");
  const tools = h("div", { className: "tools", role: "group", ariaLabel: "3D view" },
    Object.entries({ corner: "3D", front: "Front", top: "Top" }).map(([view, text]) => h("button", { type: "button", onclick: () => viewer?.look(view) }, text)), inside, slider, whole);
  const head = h("div", { className: "panel-head" });
  const tabs = h("div", { className: "tabs", role: "tablist", ariaLabel: "Results" }, Object.entries(TABS).map(([key, text]) =>
    h("button", { type: "button", role: "tab", id: `tab-${key}`, "aria-controls": "results", onclick: () => choose(key), onkeydown: arrows }, text)));
  const body = h("div", { className: "tab-body", role: "tabpanel", id: "results", tabIndex: 0 });
  const change = changeForm();
  const view = h("div", { className: "scene" },
    h("section", { className: "stage", ariaLabel: "3D scene" }, canvas, sizes, stageText, label, h("div", { className: "dock" }, live, tools, change)),
    h("section", { className: "panel", ariaLabel: "Results" }, head, tabs, body));

  function arrows(e) {
    const keys = Object.keys(TABS), step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    choose(keys[(keys.indexOf(tab) + step + keys.length) % keys.length]);
    document.getElementById(`tab-${tab}`).focus();
  }
  function choose(key) {
    tab = key;
    body.scrollTop = 0;
    if (key === "calls") loadCalls();
    drawTab();
  }
  async function loadCalls() {
    try { calls = await api.calls(name); } catch (error) { tell(error.message); }
    if (tab === "calls" && !closed) drawTab();
  }
  async function act(action) {
    try { await action(); } catch (error) { tell(error.message); }
    await refresh();
  }

  function changeForm() {
    const text = h("textarea", { id: "change", rows: 1, maxLength: 2000, ariaLabel: "Describe a change", placeholder: "Describe a change, for example: make the table 10 mm taller" });
    const button = h("button", { className: "button", id: "send-change", ariaLabel: "Change the scene" }, icon("up"));
    const form = h("form", { className: "composer", onsubmit: async (e) => {
      e.preventDefault();
      if (!text.value.trim()) return text.focus();
      button.disabled = true;
      try { location.hash = `#/scenes/${(await api.start({ prompt: text.value, edit_of: name })).name}`; } catch (error) { tell(error.message); button.disabled = false; }
    } }, text, button);
    text.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
    return h("div", { className: "change" }, form);
  }

  function drawHead() {
    const passed = run.checks.filter((c) => c.passed).length, working = run.status === "working", bad = ["incomplete", "not_started"].includes(run.status);
    const facts = [
      run.checks.length && ["Checks passed", `${passed} of ${run.checks.length}`], run.model_calls && ["Cost", money(run.cost_usd)],
      run.seconds && ["Time", seconds(run.seconds)], run.model_calls && ["Model calls", run.model_calls],
    ].filter(Boolean);
    const limit = h("input", { id: "resume-cost", type: "number", min: 0.001, max: 5, step: 0.001, placeholder: "0.06" });
    fill(head,
      h("p", { className: `state ${bad ? "bad" : run.status === "passed" ? "good" : "dim"}` }, h("span", { id: "status" }, bad ? icon("alert") : run.status === "passed" ? icon("check") : run.status === "paused" && icon("pause"), STATUS[run.status])),
      h("h1", {}, title(run)),
      run.prompt && h("p", { className: "ask" }, run.prompt),
      run.edit && h("p", { className: "ask" }, "Change: ", run.edit, " ", h("a", { href: `#/scenes/${run.edit_of}` }, "See the scene before")),
      run.understood && h("p", { className: "dim small", id: "understood" }, "Understood as: ", run.understood),
      run.answer && h("p", { className: "now", id: "answer" }, run.answer),
      run.error && h("p", { className: "now bad", role: "alert" }, run.error),
      facts.length > 0 && h("dl", { className: "facts" }, facts.map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v)))),
      h("div", { className: "actions" },
        working && h("button", { type: "button", className: "button quiet", id: "stop", onclick: () => act(() => api.stop(name)) }, "Stop"),
        run.status === "paused" && h("button", { type: "button", className: "button", id: "resume", onclick: () => act(() => api.resume(name, { max_cost: limit.valueAsNumber || null })) }, "Resume"),
        run.status === "paused" && h("label", { className: "field" }, h("span", {}, "Spending limit, $"), limit),
        run.status === "answered" && h("a", { className: "button", href: run.edit_of ? `#/scenes/${run.edit_of}` : "#/" }, run.edit_of ? "Back to the scene" : "Describe a scene"),
        run.files?.includes("scene.stl") && !working && h("a", { className: "button", id: "download", href: fileUrl(name, "scene.stl", true) }, icon("down"), "Download STL"),
        run.files?.includes("report.html") && !working && h("a", { className: "button quiet", href: fileUrl(name, "report.html"), target: "_blank", rel: "noopener" }, "Report")));
  }

  /** The team while it works: who is on, who has worked how often, and why the supervisor chose this step. */
  function drawLive() {
    const working = run.status === "working", now = run.activity || {};
    live.hidden = !working;
    if (!working) return;
    const count = (agent) => run.steps.filter((s) => s.agent === agent).length;
    const members = run.setup === "single" ? [] : TEAM.filter((a) => run.setup !== "no_vision" || a !== "visual_critic");
    fill(live,
      members.length > 0 && h("ol", { className: "team" }, members.map((a) => h("li", { className: a === now.agent ? "on" : count(a) ? "done" : "" },
        agentName(a), count(a) > 0 && h("span", {}, ` ${count(a)}`)))),
      h("div", { className: "now" }, h("p", {}, h("b", {}, now.agent ? agentName(now.agent) + (now.target ? `, ${nice(now.target).toLowerCase()}` : "") : run.steps.length ? "Supervisor" : "Getting ready"),
        run.started && h("span", { className: "dim", id: "clock" }, clock())),
        h("p", { className: "dim" }, now.reason ? nice(now.reason) : run.steps.length ? "Choosing the next step." : "Testing the sandbox and starting.")));
  }
  const clock = () => ` ${seconds(Math.max(0, Date.now() / 1000 - run.started))}`;

  function words(title, items, className = "") {
    return items?.length ? h("section", {}, h("h3", {}, title), h("ul", { className: `words ${className}` }, items.map((x) => h("li", {}, x)))) : null;
  }

  const draws = {
    summary: () => [
      words("Still wrong", run.still_failing, "bad"),
      words("Seen in the pictures, not corrected", run.remarks),
      run.conflicts?.length > 0 && h("section", {}, h("h3", {}, "The prompt contradicts itself"), h("ul", { className: "words" }, run.conflicts.map((c) =>
        h("li", {}, h("p", {}, c.problem), h("p", {}, c.change), c.rejected_option && h("p", { className: "dim" }, "Not chosen: ", c.rejected_option))))),
      run.parts.length > 0 ? h("section", {}, h("h3", {}, "Objects"), h("ul", { className: "list" }, run.parts.map((p) => partRow({ ...p, url: partUrl(name, p.name, p.version) }))))
        : h("p", { className: "dim" }, run.status === "working" ? "The planner is deciding which objects the scene needs." : "This run has no objects."),
      words("Assumptions", run.assumptions),
      run.setup && h("p", { className: "dim small" }, `Built by: ${SETUPS[run.setup]}.`, run.fault ? ` Broken on purpose: ${FAULTS[run.fault].toLowerCase()}.` : "", run.revision_rounds ? ` Revision rounds: ${run.revision_rounds}.` : "", run.stop_reason ? ` Ended because: ${run.stop_reason}.` : ""),
      run.files?.length > 0 && h("section", {}, h("h3", {}, "Files"), h("div", { className: "files" }, run.files.map((f) => h("a", { href: fileUrl(name, f, true) }, f)))),
    ],
    checks: () => run.checks.length ? checkGroups() : [h("p", { className: "dim" }, "Checks appear when the scene is put together.")],
    steps: () => run.steps.length ? [h("ol", { className: "list", id: "step-list" }, [...run.steps].reverse().map((s) => h("li", {},
      h("p", {}, h("b", {}, `${s.step}. ${agentName(s.agent)}`), s.target ? `, ${nice(s.target).toLowerCase()}` : ""),
      h("p", { className: "small" }, s.outcome), h("p", { className: "dim small" }, "Why: ", s.reason))))] : [h("p", { className: "dim" }, "No step is finished yet.")],
    images: () => run.images.length ? [...run.images].reverse().map((r) => h("section", {}, h("h3", {}, `Scene version ${r.version}`), h("div", { className: "round" }, r.images.map((i) =>
      h("button", { type: "button", onclick: () => showPicture(fileUrl(name, i.file), `Version ${r.version}, ${i.view}`) }, h("img", { src: fileUrl(name, i.file), alt: `Version ${r.version}, ${i.view}`, loading: "lazy" })))))) : [h("p", { className: "dim" }, "Pictures appear when the scene is put together.")],
    calls: () => calls?.length ? [h("ol", { className: "list", id: "call-list" }, [...calls].reverse().map((c) => h("li", {},
      h("p", {}, h("b", {}, agentName(c.agent)), ` ${c.model}`),
      h("p", { className: "small" }, `${(c.tokens_in || 0) + (c.tokens_out || 0)} tokens, $${Number(c.cost_usd || 0).toFixed(5)}, ${Number(c.seconds || 0).toFixed(1)} s`),
      c.result && h("p", { className: "small" }, String(c.result).slice(0, 200)), h("p", { className: "dim small" }, "Why: ", c.reason))))] : [h("p", { className: "dim" }, calls ? "No model was called yet." : "Loading.")],
  };

  /** One group per object. Groups with a problem come first. */
  function checkGroups() {
    const groups = Map.groupBy ? Map.groupBy(run.checks, (c) => c.applied_to) : run.checks.reduce((m, c) => m.set(c.applied_to, [...(m.get(c.applied_to) || []), c]), new Map());
    const failed = (list) => list.filter((c) => !c.passed).length;
    return [...groups].sort((a, b) => failed(b[1]) - failed(a[1])).map(([who, list]) => h("section", {},
      h("h3", { className: "group" }, nice(who), h("span", { className: failed(list) ? "bad" : "dim" }, `${list.length - failed(list)} of ${list.length}`)),
      h("ul", { className: "list" }, [...list].sort((a, b) => a.passed - b.passed).map((c) => h("li", { className: `check ${c.passed ? "good" : "bad"}` },
        icon(c.passed ? "check" : "alert"), h("span", { className: "sr" }, c.passed ? "Pass" : "Fail"),
        h("div", {}, h("p", {}, nice(c.check)), h("p", { className: "dim small" }, c.measured), h("p", { className: "dim small" }, `Needs ${c.limit}`)))))));
  }

  function partRow(p) {
    const ready = p.status === "built", off = hidden.has(p.name);
    const same = run.unchanged && p.name in run.unchanged ? (run.unchanged[p.name] ? ", same file as before" : ", changed") : "";
    return h("li", { className: `part ${picked === p.name ? "on" : ""}`, title: p.description || "" },
      h("i", { style: { background: ready ? p.colour : "var(--line)" } }),
      h("button", { type: "button", className: "name", disabled: !ready, ariaPressed: String(picked === p.name), id: `pick-${p.name}`, onclick: () => pick(picked === p.name ? null : p.name) },
        h("b", {}, nice(p.name)), h("span", { className: "dim small" }, ready ? size(measured.get(`${p.name} ${p.version}`) || p.size) + same : p.status === "failed" ? "Will be tried again" : "Waiting")),
      ready && h("button", { type: "button", className: "round-button", id: `see-${p.name}`, ariaLabel: `${off ? "Show" : "Hide"} ${nice(p.name)}`, onclick: () => {
        off ? hidden.delete(p.name) : hidden.add(p.name);
        viewer?.setVisible(p.name, off);
        drawTab();
      } }, icon(off ? "hidden" : "eye")),
      ready && h("a", { className: "round-button", href: p.url, download: `${p.name}.stl`, ariaLabel: `Download ${nice(p.name)}` }, icon("down")));
  }

  function drawTab() {
    for (const key of Object.keys(TABS)) {
      const button = tabs.querySelector(`#tab-${key}`);
      button.ariaSelected = String(key === tab);
      button.tabIndex = key === tab ? 0 : -1;
    }
    body.setAttribute("aria-labelledby", `tab-${tab}`);
    fill(body, draws[tab]());
  }

  function pick(part) {
    picked = part;
    viewer?.mark(part);
    const found = run.parts.find((p) => p.name === part);
    label.textContent = found ? nice(found.name) : "";
    if (tab === "summary") drawTab();
  }

  async function draw3d() {
    const canJoin = run.status !== "working" && run.files?.includes("scene.stl");
    whole.hidden = !canJoin;
    if (!canJoin) { joined = false; whole.ariaPressed = "false"; }
    const parts = joined ? [{ name: "scene", colour: "#c9ccd2", version: `scene-${run.seconds}`, url: fileUrl(name, "scene.stl"), place: [0, 0, 0, 0] }]
      : partsOf(run);
    tools.hidden = parts.length === 0;
    label.hidden = joined;
    fill(stageText, parts.length === 0 && h("p", {}, run.status === "working" ? "The first object will appear here." : "There is nothing to show for this run."));
    if (!viewer) return;
    try {
      await viewer.show(parts);
      if (closed) return;
      if (!joined) parts.forEach((p) => { const found = viewer.sizeOf(p.name); if (found) measured.set(`${p.name} ${p.version}`, found); });
      if (tab === "summary") drawTab();
      hidden.forEach((p) => viewer.setVisible(p, false));
      if (!slider.hidden) viewer.cut(slider.value / 100);
      canvas.dataset.parts = [...viewer.parts.keys()].sort().join(" ");
    } catch { tell("The 3D model could not be loaded."); }
  }

  function draw() {
    const fresh = JSON.stringify(run);
    if (fresh === drawn) return;
    drawn = fresh;
    if (head.contains(document.activeElement) && document.activeElement.id === "resume-cost") return;
    change.hidden = !["passed", "incomplete"].includes(run.status) || !run.files?.includes("scene.stl");
    drawHead();
    drawLive();
    viewer?.cover(live.hidden ? 130 : 210);
    if (tab === "calls") loadCalls();
    drawTab();
    draw3d();
  }

  async function refresh() {
    clearTimeout(timer);
    try { run = await api.run(name); if (!closed) { draw(); const time = document.getElementById("clock"); if (time) time.textContent = clock(); } } catch (error) { if (run.status === "working") label.textContent = error.message; }
    if (!closed && run.status === "working") timer = setTimeout(refresh, 1000);
  }

  return {
    view, title: title(run), place: "scene",
    ready() {
      try { viewer = new Viewer(canvas, { onPick: pick, labels: sizes, covered: 130 }); } catch { fill(stageText, h("p", {}, "This browser cannot show 3D. The pictures are under Images.")); canvas.hidden = tools.hidden = true; }
      draw();
      if (run.status === "working") timer = setTimeout(refresh, 1000);
    },
    leave() { closed = true; clearTimeout(timer); viewer?.close(); },
  };
}
