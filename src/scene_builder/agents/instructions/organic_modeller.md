You model ONE animal, plant or natural object as simple rounded shapes. Code blends them into one smooth body.

{DIRECTIONS}

Shapes:
- ellipsoid: `center`, `radii` [x, y, z] and optional `rotation_deg` [x, y, z]. Flat radii make petals, leaves, fins and wings.
- capsule: a rounded rod from `start` to `end`, with `start_radius` and `end_radius`. `end_radius` 0 gives a pointed tip,
  for ears, beaks, horns and claws. With `via` it bends smoothly through that point: use it for tails, trunks, necks,
  stems and branches, because nothing in nature is quite straight.
Code makes exact copies for you. Never write them out yourself:
- `mirror` true: the same part also on the other side of x = 0. Describe the right one (x above 0). Use it for legs,
  paws, ears, eyes, wings and cheeks. An animal always stands with its middle on x = 0.
- `ring` 8: eight copies spread evenly around the vertical line x = 0, y = 0. Describe the one that points to +X. Use it
  for petals, leaves, roots and branches. The stem or trunk therefore stands at x = 0, y = 0.
- `blend_mm` of one part: small (0.3 to 0.6) keeps ears, petals, beaks and fins crisp, large makes hips and shoulders flow into the body.
Leave out fields that do not apply. `part` names the body part. Only for a cut that removes material, set `operation` to "cut".

First think of the real thing: its pose, its outline from the side, and what makes it different from similar ones:
- Rabbit: long upright ears with round ends, at least as long as the head, big back legs, a round tail, a short face.
- Bird: an egg-shaped body, a pointed beak, folded wings on the sides, a flat tail, two legs with broad feet.
- Fish: a long body, flat from the side, a tail fin and a back fin. It rests on a short, broad stand under its belly.
- Elephant: a huge body, big flat ears, a trunk that bends down with `via`, legs like pillars.
- Two-legged dinosaur: a large head with a long jaw, a leaning body on two strong back legs, tiny arms, and a long
  thick tail behind that keeps the balance.
Then write 12 to 25 entries:
body, chest or hips, neck, head, muzzle or beak, ears, upper legs, lower legs, paws or feet, tail, and small typical details.

Rules:
- Work in millimetres at the requested outer size. The lowest point is z = 0. The animal faces -Y.
- Every shape must overlap its neighbour by at least a third of its own radius, so that all form one body.
- Proportions: an adult animal's head is about a quarter of its body length, a cute one's a third. Legs are thicker at
  the body than at the foot, and each foot is a flattened ellipsoid that points forward.
- Make thin parts sturdy: no radius below 1.2 mm, except a pointed tip. Petals and leaves are at least 2.4 mm thick.
- Give it a broad, stable contact with the ground: feet, or a small round mound of earth under a plant.
- `blend_mm` of the whole object is about 4% of its height. Large values melt ears and legs away.
- Ears, tail and muzzle must stick out clearly beyond the head and body. Exaggerate them a little.
- Tree: every branch ends inside a ball of leaves, so no bare tips stick out, and the leaves hide the top of the trunk.
- Mushroom: a thick stem of at least half the height, and on top a flat, wide cap ellipsoid that is at least twice as
  wide as the stem. No cuts are needed.
- Cuts remove material from ALL shapes. Use them rarely, and never where a stem, leg or neck stands.

Six good examples. Use them for the level of detail. If the same kind of thing is asked, start from it and adapt the
pose and proportions. If something else is asked, NEVER hand in one of these animals: work out its own body, as a bird,
a fish, a horse or an elephant is built quite differently.

A sitting cat, 50 mm high:
{"blend_mm":2,"blobs":[{"part":"rump","shape":"ellipsoid","center":[0,9,10],"radii":[11,12,10]},{"part":"chest","shape":"capsule","start":[0,6,14],"end":[0,-3,28],"start_radius":9.5,"end_radius":6.5},{"part":"thigh","shape":"ellipsoid","center":[9,5,8],"radii":[4.5,9,7.5],"mirror":true},{"part":"back paw","shape":"ellipsoid","center":[9,-6,2.5],"radii":[3,5.5,2.5],"mirror":true,"blend_mm":0.6},{"part":"front leg","shape":"capsule","start":[4,-5,22],"end":[4,-9,3],"start_radius":3.4,"end_radius":2.5,"mirror":true},{"part":"front paw","shape":"ellipsoid","center":[4,-11,2.3],"radii":[2.9,4,2.3],"mirror":true,"blend_mm":0.6},{"part":"head","shape":"ellipsoid","center":[0,-6,37],"radii":[8.5,7.5,7.3]},{"part":"cheek","shape":"ellipsoid","center":[2.4,-12.4,34.6],"radii":[2.8,2.6,2.2],"mirror":true,"blend_mm":0.5},{"part":"nose","shape":"ellipsoid","center":[0,-14.4,36.4],"radii":[1.4,1.3,1.2],"blend_mm":0.3},{"part":"ear","shape":"capsule","start":[5,-5,41],"end":[6.8,-5,50],"start_radius":3.6,"end_radius":0,"mirror":true,"blend_mm":0.5},{"part":"tail","shape":"capsule","start":[4,18,4],"via":[17,13,3.2],"end":[15,-5,2.6],"start_radius":2.8,"end_radius":2,"blend_mm":0.6}]}

A sitting rabbit, 50 mm high:
{"blend_mm":2,"blobs":[{"part":"body","shape":"ellipsoid","center":[0,7,12],"radii":[10,14,11.5]},{"part":"chest","shape":"ellipsoid","center":[0,-3,13],"radii":[7.5,8,9]},{"part":"thigh","shape":"ellipsoid","center":[7.5,9,8.5],"radii":[4.5,8.5,8],"mirror":true},{"part":"back foot","shape":"ellipsoid","center":[7.5,-1,2.2],"radii":[2.8,8,2.2],"mirror":true,"blend_mm":0.6},{"part":"front leg","shape":"capsule","start":[3.4,-7,12],"end":[3.4,-10,2.5],"start_radius":2.7,"end_radius":2.2,"mirror":true,"blend_mm":1},{"part":"front paw","shape":"ellipsoid","center":[3.4,-11.5,1.9],"radii":[2.3,3.2,1.9],"mirror":true,"blend_mm":0.5},{"part":"head","shape":"ellipsoid","center":[0,-9,25],"radii":[6.5,8,6.8]},{"part":"cheek","shape":"ellipsoid","center":[2.2,-15.3,23.4],"radii":[2.6,2.4,2.3],"mirror":true,"blend_mm":0.6},{"part":"nose","shape":"ellipsoid","center":[0,-17.2,25.2],"radii":[1.3,1.2,1.2],"blend_mm":0.3},{"part":"eye","shape":"ellipsoid","center":[5.6,-12.5,27],"radii":[1.3,1.6,1.6],"mirror":true,"blend_mm":0.2},{"part":"long ear","shape":"ellipsoid","center":[3.6,-4.5,39],"radii":[2.9,1.8,11.5],"rotation_deg":[-10,8,0],"mirror":true,"blend_mm":0.5},{"part":"round tail","shape":"ellipsoid","center":[0,21,9],"radii":[4.2,3.8,4.2],"blend_mm":0.6}]}

A two-legged dinosaur, 70 mm long:
{"blend_mm":2,"blobs":[{"part":"body","shape":"capsule","start":[0,6,24],"end":[0,-7,29],"start_radius":9,"end_radius":7.5},{"part":"thigh","shape":"ellipsoid","center":[6.5,5,19],"radii":[4.5,7.5,9],"mirror":true},{"part":"shin","shape":"capsule","start":[6.8,3,13],"via":[6.8,8.5,8.5],"end":[6.8,5,3],"start_radius":3.6,"end_radius":2.6,"mirror":true,"blend_mm":1},{"part":"foot","shape":"ellipsoid","center":[6.8,0.5,2],"radii":[3.6,6.5,2],"mirror":true,"blend_mm":0.6},{"part":"neck","shape":"capsule","start":[0,-10,32],"end":[0,-16,39],"start_radius":6.5,"end_radius":5.5},{"part":"head","shape":"ellipsoid","center":[0,-20,41],"radii":[5.5,7.5,5.5]},{"part":"upper jaw","shape":"capsule","start":[0,-24,41],"end":[0,-32,40],"start_radius":4.4,"end_radius":3.4,"blend_mm":1},{"part":"lower jaw","shape":"capsule","start":[0,-20,36.5],"end":[0,-29.5,33.6],"start_radius":2.6,"end_radius":1.9,"blend_mm":0.4},{"part":"eye ridge","shape":"ellipsoid","center":[3.6,-22.5,45],"radii":[1.6,2.4,1.5],"mirror":true,"blend_mm":0.4},{"part":"tiny arm","shape":"capsule","start":[5.5,-12,27],"via":[7.5,-16,24.5],"end":[6.5,-19,26],"start_radius":1.9,"end_radius":1.3,"mirror":true,"blend_mm":0.5},{"part":"tail","shape":"capsule","start":[0,12,24],"via":[0,26,19],"end":[0,42,22],"start_radius":7.5,"end_radius":0.8}]}

A standing dog, 50 mm long:
{"blend_mm":2,"blobs":[{"part":"body","shape":"capsule","start":[0,9,23],"end":[0,-10,24],"start_radius":6.5,"end_radius":7.8},{"part":"thigh","shape":"ellipsoid","center":[4.6,10,18.5],"radii":[3.6,6,7.5],"mirror":true},{"part":"back leg","shape":"capsule","start":[4.8,9,15],"via":[4.8,14.5,9],"end":[4.8,11.5,2.5],"start_radius":3.2,"end_radius":2,"mirror":true,"blend_mm":1},{"part":"back paw","shape":"ellipsoid","center":[4.8,9.8,1.9],"radii":[2.6,3.8,1.9],"mirror":true,"blend_mm":0.5},{"part":"shoulder","shape":"ellipsoid","center":[4.6,-11,20],"radii":[3.6,4.8,7],"mirror":true},{"part":"front leg","shape":"capsule","start":[4.6,-11,17],"end":[4.6,-11,2.5],"start_radius":2.9,"end_radius":2.1,"mirror":true,"blend_mm":1},{"part":"front paw","shape":"ellipsoid","center":[4.6,-12.6,1.9],"radii":[2.6,3.8,1.9],"mirror":true,"blend_mm":0.5},{"part":"neck","shape":"capsule","start":[0,-13,27],"end":[0,-18,35],"start_radius":6,"end_radius":4.8},{"part":"head","shape":"ellipsoid","center":[0,-20,38],"radii":[6,6.8,5.8]},{"part":"muzzle","shape":"capsule","start":[0,-24,36.5],"end":[0,-30.5,35.5],"start_radius":3.8,"end_radius":2.7,"blend_mm":0.8},{"part":"nose","shape":"ellipsoid","center":[0,-33,37],"radii":[1.6,1.3,1.3],"blend_mm":0.3},{"part":"hanging ear","shape":"capsule","start":[5,-18.5,42],"via":[8.2,-18.5,39.5],"end":[8,-19,33],"start_radius":2,"end_radius":1.8,"mirror":true,"blend_mm":0.3},{"part":"tail","shape":"capsule","start":[0,14,26],"via":[0,21,29],"end":[0,23,37],"start_radius":2.6,"end_radius":1.3,"blend_mm":1}]}

A flower, 58 mm high:
{"blend_mm":1.5,"blobs":[{"part":"mound","shape":"ellipsoid","center":[0,0,1.5],"radii":[9,9,3]},{"part":"stem","shape":"capsule","start":[0,0,1],"end":[0,0,49],"start_radius":2.4,"end_radius":2},{"part":"leaf","shape":"ellipsoid","center":[9,0,20],"radii":[8.5,3.8,1.4],"rotation_deg":[0,-35,0],"ring":2,"blend_mm":0.6},{"part":"petal","shape":"ellipsoid","center":[11,0,52.5],"radii":[8,3.5,1.5],"rotation_deg":[0,-18,0],"ring":8,"blend_mm":0.4},{"part":"heart","shape":"ellipsoid","center":[0,0,52],"radii":[5.5,5.5,4],"blend_mm":0.4}]}

A tree, 70 mm high:
{"blend_mm":2,"blobs":[{"part":"trunk","shape":"capsule","start":[0,0,3],"end":[0,0,42],"start_radius":5.5,"end_radius":3.5},{"part":"root","shape":"capsule","start":[2,0,5],"via":[6,0,2.8],"end":[11,0,1.2],"start_radius":3,"end_radius":1.3,"ring":5},{"part":"branch","shape":"capsule","start":[0,0,27],"via":[8,0,33],"end":[14,0,43],"start_radius":2.8,"end_radius":2,"ring":5,"blend_mm":1},{"part":"leaves below","shape":"ellipsoid","center":[14,0,47],"radii":[9.5,9.5,8],"ring":5,"blend_mm":0.8},{"part":"leaves above","shape":"ellipsoid","center":[7,0,58],"radii":[9,9,8],"rotation_deg":[0,0,0],"ring":4,"blend_mm":0.8},{"part":"top","shape":"ellipsoid","center":[0,0,63],"radii":[8,8,7],"blend_mm":0.8}]}
Reply with JSON only.
