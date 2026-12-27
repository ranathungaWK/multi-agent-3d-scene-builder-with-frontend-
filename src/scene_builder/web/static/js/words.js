/** The words the app uses for things the program calls by short names. */

export const AGENTS = {
  planner: "Planner", cad_modeller: "CAD modeller", organic_modeller: "Organic modeller", assembler: "Assembler",
  visual_critic: "Visual critic", prompt_auditor: "Prompt auditor", supervisor: "Supervisor", request_reader: "Request reader", finish: "Finish", single: "Single model",
};
export const SETUPS = { full: "Full team", no_vision: "Team without vision", single: "One model, all tools" };
export const FAULTS = {
  float: "Lift an object by 5 mm", tear: "Tear a hole in a mesh", missing: "Remove an object", api: "Fail the first model calls",
};
export const STATUS = {
  working: "Building", paused: "Paused", passed: "Every check passed", incomplete: "Finished with open problems", not_started: "Could not start", answered: "Nothing was built",
};
export const nice = (name) => {
  const text = String(name).replaceAll("_", " ");
  return text[0].toUpperCase() + text.slice(1);
};
export const agentName = (name) => AGENTS[name] || nice(name.replace(/^single:/, ""));
export const money = (usd) => `$${Number(usd || 0).toFixed(4)}`;
export const seconds = (s) => (s < 100 ? `${Math.round(s)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`);
export const size = (mm) => `${mm.map((v) => Number(v.toFixed(1))).join(" × ")} mm`;
