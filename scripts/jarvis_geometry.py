import math

import bpy
from mathutils import Matrix, Vector

TOL = 0.005
OVERLAP = 0.01
_previous = None


def _resolve(ref):
    if not isinstance(ref, str):
        return ref
    fresh = [
        o for o in bpy.data.objects
        if _previous is not None
        and o.session_uid not in _previous
        and (o.name == ref or o.name.rpartition(".")[0] == ref)
    ]
    obj = max(fresh, key=lambda o: o.session_uid) if fresh else bpy.data.objects.get(ref)
    if obj is None:
        names = ", ".join(o.name for o in bpy.data.objects)
        raise ValueError(f"No object named '{ref}'. Existing objects: {names}")
    return obj


def _update():
    bpy.context.view_layer.update()


def _box(ref):
    obj = _resolve(ref)
    _update()
    points = [
        o.matrix_world @ v.co
        for o in [obj, *obj.children_recursive]
        if o.type == "MESH"
        for v in o.data.vertices
    ] or [obj.matrix_world.translation.copy()]
    low = Vector(min(p[i] for p in points) for i in range(3))
    high = Vector(max(p[i] for p in points) for i in range(3))
    return low, high


def _move(obj, delta):
    _update()
    matrix = obj.matrix_world.copy()
    matrix.translation += Vector(delta)
    obj.matrix_world = matrix
    _update()


def ground_on(obj, z=0.0, sink=0.0):
    obj = _resolve(obj)
    low, _ = _box(obj)
    _move(obj, (0, 0, z - sink - low.z))
    return obj


def stack_on(obj, base, overlap=OVERLAP, center=True):
    obj = _resolve(obj)
    low, high = _box(obj)
    base_low, base_high = _box(base)
    dx = (base_low.x + base_high.x - low.x - high.x) / 2 if center else 0
    dy = (base_low.y + base_high.y - low.y - high.y) / 2 if center else 0
    _move(obj, (dx, dy, base_high.z - overlap - low.z))
    return obj


def _duplicate(obj, parent=None):
    clone = obj.copy()
    for collection in obj.users_collection:
        collection.objects.link(clone)
    if parent is not None:
        clone.parent = parent
        clone.matrix_parent_inverse = obj.matrix_parent_inverse.copy()
    for child in obj.children:
        _duplicate(child, clone)
    return clone


def place_ring_around(obj, target, count=8, radius=None, z=None):
    obj = _resolve(obj)
    count = max(1, int(count))
    low, high = _box(obj)
    target_low, target_high = _box(target)
    center = (target_low + target_high) / 2
    if radius is None:
        radius = (
            max(target_high.x - target_low.x, target_high.y - target_low.y) / 2
            + min(high.x - low.x, high.y - low.y) / 2
            - OVERLAP
        )
    bottom = target_low.z if z is None else z
    pivot = Vector(((low.x + high.x) / 2, (low.y + high.y) / 2, low.z))
    original = obj.matrix_world.copy()
    items = [obj] + [_duplicate(obj) for _ in range(count - 1)]
    _update()
    for index, item in enumerate(items):
        angle = math.tau * index / count
        spot = Vector((
            center.x + radius * math.cos(angle),
            center.y + radius * math.sin(angle),
            bottom,
        ))
        item.matrix_world = (
            Matrix.Translation(spot)
            @ Matrix.Rotation(angle, 4, "Z")
            @ Matrix.Translation(-pivot)
            @ original
        )
    _update()
    return items


def floating(obj):
    obj = _resolve(obj)
    for item in [obj, *obj.children_recursive]:
        item["floating"] = True
    return obj


def _touch(a, b):
    return all(a[0][i] <= b[1][i] + TOL and b[0][i] <= a[1][i] + TOL for i in range(3))


def _under(a, b):
    return all(a[0][i] < b[1][i] and b[0][i] < a[1][i] for i in range(2))


def settle(parts):
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for _ in range(len(meshes) + 1):
        boxes = {o: _box(o) for o in meshes}
        loose = [o for o in parts if o.type == "MESH" and not o.get("floating")]
        supported = {o for o in meshes if o not in loose or boxes[o][0].z <= TOL}
        queue = list(supported)
        while queue:
            current = queue.pop()
            for other in loose:
                if other not in supported and _touch(boxes[current], boxes[other]):
                    supported.add(other)
                    queue.append(other)
        hanging = [o for o in loose if o not in supported]
        if not hanging:
            return
        cluster = [min(hanging, key=lambda o: boxes[o][0].z)]
        for current in cluster:
            cluster += [
                o for o in hanging
                if o not in cluster and _touch(boxes[current], boxes[o])
            ]
        drops = []
        for member in cluster:
            bottom = boxes[member][0].z
            tops = [
                boxes[s][1].z for s in supported
                if _under(boxes[member], boxes[s]) and boxes[s][1].z <= bottom + TOL
            ]
            drops.append(bottom - max(tops) + OVERLAP if tops else bottom)
        drop = min(drops)
        for member in cluster:
            if member.parent not in cluster:
                _move(member, (0, 0, -drop))


def _upright(obj):
    return abs(obj.matrix_world.to_3x3().col[2].normalized().z) > 0.999


def _coincident(a, b):
    same_sides = all(
        abs(a[side][i] - b[side][i]) < 0.002 for side in range(2) for i in range(2)
    )
    shared = min(a[1].z, b[1].z) - max(a[0].z, b[0].z)
    shortest = min(a[1].z - a[0].z, b[1].z - b[0].z)
    return same_sides and shared > shortest * 0.5


def fix_z_fighting(parts):
    meshes = sorted(
        (o for o in parts if o.type == "MESH"),
        key=lambda o: _box(o)[1].z - _box(o)[0].z,
        reverse=True,
    )
    for index, trim in enumerate(meshes):
        if not _upright(trim):
            continue
        for _ in range(index):
            if not any(_coincident(_box(trim), _box(o)) for o in meshes[:index]):
                break
            trim.scale.x *= 1.03
            trim.scale.y *= 1.03


def material_preview():
    for manager in bpy.data.window_managers:
        for window in manager.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.spaces.active.shading.type = "MATERIAL"
                    area.tag_redraw()


def _color(material):
    if material.node_tree:
        for node in material.node_tree.nodes:
            key = {"BSDF_PRINCIPLED": "Base Color", "EMISSION": "Color"}.get(node.type)
            if key:
                return node.inputs[key].default_value
    return material.diffuse_color


def scene_summary(limit=60):
    _update()
    items = []
    for obj in list(bpy.context.scene.objects)[:limit]:
        if obj.type not in {"MESH", "EMPTY"}:
            continue
        low, high = _box(obj)
        entry = {
            "name": obj.name,
            "type": obj.type.lower(),
            "center": [round(v, 2) for v in (low + high) / 2],
            "size": [round(v, 2) for v in high - low],
        }
        if obj.parent:
            entry["parent"] = obj.parent.name
        material = getattr(obj, "active_material", None)
        if material:
            entry["color"] = [round(v, 2) for v in _color(material)[:3]]
        items.append(entry)
    return items


def run(code, namespace):
    global _previous
    namespace.update(
        ground_on=ground_on,
        stack_on=stack_on,
        place_ring_around=place_ring_around,
        floating=floating,
    )
    before = {o.session_uid for o in bpy.data.objects}
    _previous = before
    try:
        exec(code, namespace)
    finally:
        _previous = None
    created = [o for o in bpy.context.scene.objects if o.session_uid not in before]
    if created:
        fix_z_fighting(created)
        settle(created)
        material_preview()
    _update()
