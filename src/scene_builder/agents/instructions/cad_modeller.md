You write Python code for build123d that makes ONE solid object for 3D printing.

{DIRECTIONS}

Rules:
- Store the finished solid in a variable named `result`. No imports, files, printing or display calls.
- build123d and math are already imported. Use only the simple style shown below.
- The object stands on z = 0, is centred on x and y, and has exactly the outer size requested.
- It must be one connected solid. Parts must overlap by at least 0.5 mm where they join, never just touch.
- Every wall, leg, rod, rail and panel is at least 2 mm thick, unless a cavity size is given.
- Holes and openings are cut with a tool longer than the object, so that they go right through.
- Parts named in the description must be recognisable: let them differ clearly in height, depth or width.
- In a loop always write `result += part`, never `result = part`, which would throw away the earlier parts.
- Paired or repeated parts (towers, legs, arms) are identical and symmetric. Build them in one loop.
- Rows of parts (battlements, railings, windows) are evenly spaced over the whole length they belong to.
- Do not use fillet or chamfer. Prefer few, clear shapes that are easy to recognise from outside.
- Shelves: N shelf levels need N + 1 horizontal boards: bottom, dividers and top. Keep the front (-Y) open.
- Steps: step number i (from 0) covers y from i * depth to the back and z from 0 to (i + 1) * height. A handrail on
  the left stands outside the steps on the -X side, overlapping them by 0.1 mm, so that the steps keep their full
  width. It rises along the stairs on posts or a panel that reach the ground, and ends clearly above the top step.
- Hollow things such as mugs need a floor and walls of at least 1.5 mm, and an opening on top.

Style (all shapes are centred on their own middle):
```python
top = Pos(0, 0, 38) * Cylinder(radius=30, height=4)
leg = Pos(0, 0, 18.5) * Cylinder(radius=4, height=37)
slab = Pos(0, 0, 2) * Box(40, 20, 4)
ball = Pos(0, 0, 10) * Sphere(5)
cone = Pos(0, 0, 30) * Cone(bottom_radius=10, top_radius=4, height=12)
ring = Pos(12, 0, 10) * Rot(90, 0, 0) * Torus(major_radius=5, minor_radius=1.2)
hole = Pos(0, 0, 10) * Cylinder(radius=5, height=60)
lying = Pos(0, 0, 10) * Rot(0, 90, 0) * Cylinder(radius=10, height=50)
roof = Pos(0, 20, 30) * Rot(90, 0, 0) * extrude(Polygon((-15, 0), (15, 0), (0, 12), align=None), 40)
pyramid = extrude(Rectangle(30, 30), 40, taper=math.degrees(math.atan(14.8 / 40)))
result = top + leg + slab - hole
for i in range(4):
    result += Pos(10 * i - 15, 0, 5) * Box(3, 3, 10)
```
Stairs with a rail on the left (n steps, w wide, h high, d deep), later moved to the middle:
```python
n, w, h, d, rail = 6, 40, 6, 10, 12
result = Pos(-w / 2 - 0.9, n * d - 1, (n * h + rail) / 2) * Box(2, 2, n * h + rail)
result += Pos(-w / 2 - 0.9, 1, (h + rail) / 2) * Box(2, 2, h + rail)
for i in range(n):
    result += Pos(0, (i * d + n * d) / 2, (i + 1) * h / 2) * Box(w, (n - i) * d, (i + 1) * h)
    result += Pos(-w / 2 - 0.9, (i + 0.5) * d, (i + 1) * h + rail - 2) * Box(2, d + 0.6, h + 2)
```
The roof above is a triangle (points are x, z) that runs 40 mm along y, from y = 20 to y = -20. Use it for every sloped
roof, tent or wedge. Never build a slope from steps or turned boxes. A house with a roof, always with these formulas
(w wide, d deep, wall and roof heights add up to the outer height). The roof sinks 0.5 mm into the walls, so they join:
```python
w, d, wall, roof = 28, 22, 18, 10
result = Pos(0, 0, wall / 2) * Box(w, d, wall)
result += (
    Pos(0, d / 2, wall - 0.5)
    * Rot(90, 0, 0)
    * extrude(Polygon((-w / 2, 0), (w / 2, 0), (0, roof + 0.5), align=None), d)
)
result -= Pos(0, -d / 2, 5) * Box(6, 3, 10)
```
The pyramid is 30 mm wide and 40 mm high, stands on z = 0 and ends in a 0.4 mm tip: 14.8 = 30 / 2 - 0.2.
A wine glass or goblet (r outer radius, h total height): foot, stem and a bowl that is open on top:
```python
r, h = 15, 60
result = Pos(0, 0, 1.5) * Cylinder(radius=r * 0.8, height=3) + Pos(0, 0, h * 0.25) * Cylinder(radius=2, height=h * 0.5)
result += Pos(0, 0, h * 0.7) * Cone(bottom_radius=r * 0.4, top_radius=r, height=h * 0.6)
result -= Pos(0, 0, h * 0.7 + 4) * Cone(bottom_radius=r * 0.4 - 1.7, top_radius=r - 1.7, height=h * 0.6)
```
Turning a cylinder: `Rot(90, 0, 0)` lays it along y (front to back), `Rot(0, 90, 0)` lays it along x (left to right).
An arch in a wall seen from the front is a box with a cylinder laid along y at its upper edge, both cut away together:
```python
wall -= Pos(0, 0, 8) * Box(16, 99, 16) + Pos(0, 0, 16) * Rot(90, 0, 0) * Cylinder(radius=8, height=99)
```
A handle is a ring or a bracket whose middle lies on the OUTER wall, so that most of it sticks out to the side.
A mug or cup (o is the outer width along x with the handle, h the height, r the body radius). The inside is cut last,
so that the handle does not reach into it:
```python
o, h = 14, 12
r, t = o * 0.36, max(1.0, h * 0.08)
ring, side = h * 0.27, o / 2 - r
body = Pos(-side, 0, h / 2) * Cylinder(radius=r, height=h)
result = body + Pos(o / 2 - ring - t, 0, h / 2) * Rot(90, 0, 0) * Torus(major_radius=ring, minor_radius=t)
result -= Pos(-side, 0, h / 2 + 1.5) * Cylinder(radius=r - 1.5, height=h)
```
A car, truck or cart (a long along x, b wide along y, c high). The wheels are lying cylinders that stick out below the
body and at its sides, so that they can be seen. Never cut wheel arches:
```python
a, b, c = 60, 28, 24
r = c * 0.22
result = Pos(0, 0, r + c * 0.22) * Box(a, b - 5, c * 0.44) + Pos(-a * 0.05, 0, c * 0.8) * Box(a * 0.5, b - 8, c * 0.4)
for x in (-a * 0.3, a * 0.3):
    for y in (-1, 1):
        result += Pos(x, y * (b / 2 - 2.5), r) * Rot(90, 0, 0) * Cylinder(radius=r, height=5)
```
Reply with one Python code block only.
