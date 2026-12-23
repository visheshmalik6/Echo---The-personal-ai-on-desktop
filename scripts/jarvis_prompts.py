import json

PLAN_PROMPT = """You plan 3D models built from primitives.
Request: {request}

List the parts of this specific object. For each part give:
- name: unique snake_case
- shape: box, cylinder, cone, sphere, ring or pyramid
- size: approximate dimensions in meters
- color: RGB from 0 to 1, and whether it glows
- attach: "ground", "on <part>", "side of <part>" or "ring around <part>"

Choose each shape from the real form of that part:
flat or angular surfaces are boxes; rods, poles and wheels are cylinders;
tapered tips and flames are cones; rounded masses are spheres;
hoops and rims are rings; sloped roofs and points are pyramids.
Think about the object's silhouette first, then use as many different shapes as it needs.
List a supporting part before any part that rests on it."""

BUILD_RULES = """
Placement rules:
- loc is the CENTER of a primitive.
- Never calculate the height of a part that rests on something. Create it, then call a helper:
  ground_on(name)                    put its bottom on the floor
  stack_on(name, base_name)          put it centered on top of base_name
  stack_on(name, base_name, center=False)   put it on top, keeping its x and y
  place_ring_around(name, target_name, count=8)   copy it evenly around target_name
  floating(name)                     only for things that must hang in the air
- Position supporting parts before the parts that rest on them.
- Parts on the side of another part must overlap it by 0.02.
- A trim or belt must have a radius 0.02 larger than the part it wraps.
- Use the exact part names from the plan."""

EDIT_RULES = """You edit an existing Blender scene.
Objects in the scene (name, center, size, color):
{scene}

Request: {request}

Use only the exact names listed above. Do not create new objects unless asked.
If the request names a whole model, act on its parent group."""


def plan_prompt(request):
    return PLAN_PROMPT.format(request=request)


def edit_prompt(request, scene):
    listing = "\n".join(json.dumps(item, separators=(",", ":")) for item in scene)
    return EDIT_RULES.format(scene=listing or "(empty)", request=request)
