/** Takes the pictures for the gallery: every scene in the same light and the same colours as in the 3D view. */

import { api, fileUrl, partUrl } from "./api.js";
import { Viewer } from "./viewer.js";

const taken = new Map(); // Pictures stay in memory until the page is closed.
let viewer, line = Promise.resolve(), waiting = 0;

export const partsOf = (run) => run.parts.filter((p) => p.status === "built").map((p) => ({ ...p, url: partUrl(run.name, p.name, p.version) }));

/** Pictures are taken one after the other. "wanted" says if somebody still needs this one. */
export function photograph(row, wanted) {
  const key = `${row.name} ${row.changed}`;
  if (taken.has(key)) return Promise.resolve(taken.get(key));
  waiting++;
  const next = line.then(async () => {
    try {
      if (!wanted()) return null;
      if (!taken.has(key)) taken.set(key, await take(row.name));
      return taken.get(key);
    } catch {
      return row.picture ? fileUrl(row.name, row.picture) : null; // Without WebGL the picture of the vision model is shown.
    } finally {
      if (!--waiting) { viewer?.close(); viewer = null; }
    }
  });
  line = next;
  return next;
}

async function take(name) {
  viewer ||= new Viewer(document.createElement("canvas"), { size: [720, 540] });
  await viewer.show([]);
  viewer.ball = null;
  viewer.seen = false;
  const parts = partsOf(await api.run(name));
  if (!parts.length) throw new Error("nothing to show");
  await viewer.show(parts);
  return URL.createObjectURL(await viewer.picture());
}
