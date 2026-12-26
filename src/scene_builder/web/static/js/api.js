/** Talks to the local server. */

async function call(path, options = {}) {
  let answer;
  try {
    answer = await fetch(path, options);
  } catch {
    throw new Error("The program does not answer. Start it again in the terminal with: uv run scene-builder-web");
  }
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(new Error(sentence(data.detail || "Something went wrong")), { status: answer.status });
  return data;
}

const sentence = (text) => text[0].toUpperCase() + text.slice(1) + (/[.!?]$/.test(text) ? "" : ".");
const get = (path) => call(path);
const post = (path, body = {}) =>
  call(path, { method: "POST", headers: { "Content-Type": "application/json", "X-Scene-Builder": "1" }, body: JSON.stringify(body) });
const run = (name) => `/api/runs/${encodeURIComponent(name)}`;

export const api = {
  status: () => get("/api/status"),
  examples: () => get("/api/examples"),
  comparison: () => get("/api/comparison"),
  testSandbox: () => post("/api/sandbox/test"),
  setUpDocker: () => post("/api/sandbox/docker"),
  runs: () => get("/api/runs"),
  run: (name) => get(run(name)),
  calls: (name) => get(`${run(name)}/calls`),
  start: (body) => post("/api/runs", body),
  stop: (name) => post(`${run(name)}/stop`),
  resume: (name, body) => post(`${run(name)}/resume`, body),
};
export const fileUrl = (name, file, download) => `${run(name)}/files/${file}${download ? "?download=true" : ""}`;
export const partUrl = (name, part, version) => `${run(name)}/parts/${part}.stl?v=${encodeURIComponent(version)}`;
