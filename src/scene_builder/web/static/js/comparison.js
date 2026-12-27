/** The comparison page: was the team better than one model? The headline follows from the data. */

import { api } from "./api.js";
import { h, icon } from "./dom.js";
import { SETUPS, money, seconds } from "./words.js";

export async function comparisonPage() {
  const { setups, picture } = await api.comparison();
  const GATES = ["No battlements, flat opening", "", "Towers cut off", "Towers lying down", "", "", "Flat opening", "", ""]; // Judged by eye, in the order of the picture.
  const team = setups.find((s) => s.setup === "full"), one = setups.find((s) => s.setup === "single");
  if (!team || !one) return { title: "Comparison", view: h("div", { className: "article" }, h("h1", {}, "No comparison yet."), h("p", { className: "lead" }, "Run it in the terminal: uv run python scripts/run_comparison.py")) };

  const rate = (s) => s.correct / s.runs;
  const headline = rate(one) === rate(team) ? "One model did as well as the team." : rate(one) > rate(team) ? "One model did better than the team." : "The team did better than one model.";
  const bars = (title, value, words) => {
    const most = Math.max(...setups.map(value)) || 1;
    return h("div", {}, h("h3", {}, title), setups.map((s) => h("div", { className: `bar ${s === team ? "first" : ""}` },
      h("div", {}, h("span", {}, SETUPS[s.setup]), h("b", {}, words(value(s), s))), h("i", { style: { width: `${(100 * value(s)) / most}%` } }))));
  };
  const prompts = Object.keys(team.prompts);
  return { title: "Comparison", view: h("div", { className: "article" },
    h("h1", {}, headline),
    h("p", { className: "lead" }, `${prompts.length} prompts, built ${setups.reduce((n, s) => n + s.runs, 0)} times in three setups with the same tools, checks and limits.`),
    h("section", { className: "bars" },
      bars("Runs that pass every check", (s) => s.correct, (v, s) => `${v} of ${s.runs}`),
      bars("Average time", (s) => s.seconds, (v) => `${v.toFixed(1)} s`),
      bars("Average cost", (s) => s.cost_usd, money)),
    picture && h("section", {}, h("h2", {}, "Passing is not the same as looking right"),
      h("p", { className: "lead" }, "The checks measure solids, sizes, contact and holes. All nine gatehouses below pass them, but only five match the words of the prompt."),
      h("div", { className: "gates" }, GATES.map((wrong, i) => h("figure", {},
        h("div", { className: "gate" }, h("img", { src: "/api/comparison/gatehouses.png", alt: wrong ? `A gatehouse: ${wrong.toLowerCase()}` : "A gatehouse that matches the prompt", loading: "lazy", style: { left: `${-100 * (i % 3)}%`, top: `${(-100 * (Math.floor(i / 3) * 346 + 40)) / 303}%` } })),
        h("figcaption", {}, h("span", { className: wrong ? "bad" : "good" }, icon(wrong ? "alert" : "check"), wrong || "Looks right"), h("span", { className: "dim small" }, `${SETUPS[["full", "no_vision", "single"][Math.floor(i / 3)]]}, run ${(i % 3) + 1}`)))))),
    h("section", {}, h("h2", {}, "By prompt"), h("div", { className: "scroll" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Prompt"), setups.map((s) => h("th", {}, SETUPS[s.setup])))),
      h("tbody", {}, prompts.map((p) => h("tr", {}, h("td", {}, p), setups.map((s) => h("td", {}, `${s.prompts[p].correct} of ${s.prompts[p].runs}, ${money(s.prompts[p].cost_usd)}, ${seconds(s.prompts[p].seconds)}`)))))))),
  ) };
}
