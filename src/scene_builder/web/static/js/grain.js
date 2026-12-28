/** Draws the soft cloud of dots behind the start page. The dots are random, but the same on every visit. */

const CLOUDS = [[0.52, 0.18, 0.2, 0.42], [0.74, 0.42, 0.2, 0.36], [0.42, 0.62, 0.17, 0.3], [0.5, 0.92, 0.32, 0.5]]; // x, y, size, density

export function drawGrain(canvas) {
  const wide = (canvas.width = 300), high = (canvas.height = 360), paper = canvas.getContext("2d");
  paper.fillStyle = getComputedStyle(canvas).color;
  let seed = 7;
  const chance = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let y = 0; y < high; y++) for (let x = 0; x < wide; x++) {
    const density = CLOUDS.reduce((sum, [cx, cy, size, most]) => sum + most * Math.exp(-((x / wide - cx) ** 2 + (y / high - cy) ** 2) / (size * size)), 0);
    if (density > 0.05 && chance() < density) paper.fillRect(x, y, 1, 1);
  }
}
