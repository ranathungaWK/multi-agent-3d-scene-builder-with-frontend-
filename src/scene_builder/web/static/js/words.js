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

/** Names for the scenes that come with the program. */
const TITLES = {
  prompt_1_cube: "Cube with a hole", prompt_2_table_mug_cat: "Table, mug and cat", prompt_3_staircase: "Staircase", prompt_4_living_room: "Living room",
  prompt_5_rabbit_log: "Rabbit and hollow log", prompt_6_gatehouse: "Castle gatehouse", prompt_7_ball_in_box: "Ball in a box", prompt_8_edit: "Living room, changed",
  example_visual_correction: "Table with a corrected mug", fault_float: "Floating mug", fault_tear: "Torn cube", fault_missing: "Missing mushroom", fault_api: "Failed model calls",
};

/** A short name for a scene: the name somebody chose, or else the first words of the request. */
export function title(run) {
  if (TITLES[run.name]) return TITLES[run.name];
  if (run.edit) return short(run.edit);
  return /_\d{8}_\d{6}(_\d+)?$/.test(run.name) ? short(run.prompt) : nice(run.name);
}
export function short(text) {
  const first = text.split(/[:.]\s/)[0].trim(), words = first.length <= 46 ? first : `${first.slice(0, 44).replace(/[\s,]+\S*$/, "")}\u2026`;
  return words && words[0].toUpperCase() + words.slice(1);
}
