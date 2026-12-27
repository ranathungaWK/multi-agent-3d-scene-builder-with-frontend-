/** The settings window: key, sandbox and models. */

import { api } from "./api.js";
import { fill, h, icon, tell } from "./dom.js";

const box = document.getElementById("settings");

export async function openSettings() {
  draw(await api.status());
  if (!box.open) box.showModal();
}

function draw(status) {
  const sandbox = status.sandbox;
  const work = (label, doing, action) => h("button", { type: "button", className: "button quiet", onclick: async (e) => {
    const buttons = box.querySelectorAll(".button");
    buttons.forEach((b) => { b.disabled = true; });
    e.target.textContent = doing;
    try { status.sandbox = await action(); } catch (error) { tell(error.message); }
    draw(status);
  } }, label);
  fill(box, h("div", { className: "sheet" },
    h("div", { className: "sheet-head" }, h("h2", { id: "settings-title" }, "Settings"), h("button", { type: "button", className: "round-button", ariaLabel: "Done", onclick: () => box.close() }, icon("close"))),
    h("section", {}, h("h3", {}, "OpenRouter key"),
      status.key ? h("p", { className: "good" }, "A key is added. It stays on this computer and is never shown here.")
        : h("p", {}, "No key yet. Copy the file ", h("code", {}, ".env.example"), " to ", h("code", {}, ".env"), " in the project folder, write your key after ", h("code", {}, "OPENROUTER_API_KEY="), " and open this window again.")),
    h("section", {}, h("h3", {}, "Sandbox"),
      h("p", { className: "dim" }, "Code written by a model runs in a locked box, without network or your files."),
      sandbox && h("p", { className: sandbox.ready ? "good" : "bad", id: "sandbox-result" }, sandbox.ready ? `Safe. ${sandbox.name} stopped every test attack.` : sandbox.problem),
      h("div", { className: "actions" }, work("Test the sandbox", "Testing", api.testSandbox), work("Set up Docker", "Setting up, this takes minutes", api.setUpDocker)),
      h("p", { className: "dim small" }, "Docker is needed on macOS and Windows only.")),
    h("section", {}, h("h3", {}, "Models"),
      h("p", {}, "Decisions and planning: ", h("code", {}, status.models.routing)),
      h("p", {}, "Modelling and vision: ", h("code", {}, status.models.making)),
      h("p", {}, "Backup: ", h("code", {}, status.models.backup)))));
}
