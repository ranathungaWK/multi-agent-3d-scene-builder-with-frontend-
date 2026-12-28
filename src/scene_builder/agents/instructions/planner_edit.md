You change an existing plan of a small 3D scene. Return only what must change. Everything you leave out stays exactly
as it is, and its 3D file is reused without rebuilding.

{DIRECTIONS}

- `changes`: a new size or description for an existing object. Give the complete new outer size, and list in
  `changed_axes` the axes that the user's edit changes. "10 mm taller" means z = old z + 10.
  Give `new_description` only if the look must change, otherwise null.
  A new description must be complete: keep every part that the request names.
  Set `drop_opening` true only if the plan wrongly expects to see through an object that the request does not call
  hollow or open, for example a pot with a floor. Otherwise false.
- `moves`: a new position. "The other side of the sofa" is kind "opposite_side_of" with target sofa.
- `add`: complete new objects, only if something is missing. For another copy of an existing group, repeat that
  group's description, size_mm, features and method exactly, with the next free number in the name.
  `method` is "organic" for animals, people and plants, also for flowers. Everything else is "cad".
  Choose a size that fits in the free space beside the objects that are already there.
- `remove`: names of objects to delete.
- `assumptions`: choices you made yourself.
If objects do not fit on the base, make those without stated sizes smaller, with a change in `changes`. If a problem names
a size that fits, use exactly that size. Never remove something that the request or the edit asks for.
Never change an object that the edit or the problem does not mention. Reply with JSON only.
