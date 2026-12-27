/** Chooses which page to show for the address after "#". */

import { fill, h, tell } from "./dom.js";
import { comparisonPage } from "./comparison.js";
import { homePage } from "./home.js";
import { scenePage } from "./scene.js";
import { openSettings } from "./settings.js";

const page = document.getElementById("page");
let leave = () => {};
let visit = 0;

async function show(event) {
  const now = ++visit;
  leave();
  leave = () => {};
  const [, place, name] = location.hash.split("/");
  document.querySelectorAll("nav a").forEach((a) => {
    const here = a.hash === (place === "comparison" ? "#/comparison" : "#/");
    here ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  });
  try {
    const make = place === "scenes" && name ? () => scenePage(decodeURIComponent(name)) : place === "comparison" ? comparisonPage : homePage;
    const made = await make();
    if (now !== visit) return made.leave?.();
    leave = made.leave || leave;
    document.body.dataset.place = made.place || "";
    fill(page, made.view);
    document.title = made.title ? `${made.title} · Scene Builder` : "Scene Builder";
    made.ready?.();
    window.scrollTo(0, 0);
    if (event) page.focus({ preventScroll: true });
  } catch (error) {
    if (now === visit) fill(page, h("div", { className: "article" }, h("h1", {}, "This page cannot be shown."), h("p", { className: "lead" }, error.message), h("p", {}, h("a", { href: "#/" }, "Go to your scenes"))));
  }
}

document.getElementById("open-settings").addEventListener("click", () => openSettings().catch((e) => tell(e.message)));
window.addEventListener("hashchange", () => { document.getElementById("settings").close(); show(); });
show();
