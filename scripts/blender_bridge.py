import json
import math
import os
import queue
import socket
import sys
import threading
import traceback
import bpy

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import jarvis_geometry

HOST = "127.0.0.1"
PORT = 9876
command_queue = queue.Queue()
active_groups = {}


def _apply_mat(obj, color, glow):
    rgba = (
        float(color[0]),
        float(color[1]),
        float(color[2]),
        float(color[3]) if len(color) > 3 else 1.0,
    )
    mat = bpy.data.materials.new(name=f"{obj.name}_Mat")
    glow_val = float(glow or 0.0)
    if glow_val > 0:
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        out_node = nodes.new(type="ShaderNodeOutputMaterial")
        emit_node = nodes.new(type="ShaderNodeEmission")
        emit_node.inputs["Color"].default_value = rgba
        emit_node.inputs["Strength"].default_value = glow_val
        links.new(emit_node.outputs["Emission"], out_node.inputs["Surface"])
    else:
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = rgba
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def _finalize_obj(obj, name, rot, color, glow, parent):
    obj.name = name
    obj.rotation_euler = rot
    if isinstance(parent, str):
        parent = active_groups.get(parent) or bpy.data.objects.get(parent)
    if parent is not None:
        obj.parent = parent
    _apply_mat(obj, color, glow)
    return obj


def _pick_rot(rot, kwargs):
    return kwargs.get("rotation", kwargs.get("rotation_euler", rot))


def make_group(name):
    empty = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(empty)
    empty.location = (0.0, 0.0, 0.0)
    active_groups[name] = empty
    return empty


def add_box(name, loc=None, size=None, rot=(0, 0, 0), color=(0.8, 0.8, 0.8), glow=0.0, parent=None, **kwargs):
    loc = loc if loc is not None else kwargs.get("location", (0.0, 0.0, 0.0))
    size = size if size is not None else kwargs.get("scale", kwargs.get("dimensions", (1.0, 1.0, 1.0)))
    rot = _pick_rot(rot, kwargs)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.active_object
    obj.scale = size
    return _finalize_obj(obj, name, rot, color, glow, parent)


def add_cylinder(name, loc=None, radius=None, height=None, rot=(0, 0, 0), vertices=32, color=(0.8, 0.8, 0.8), glow=0.0, parent=None, **kwargs):
    loc = loc if loc is not None else kwargs.get("location", (0.0, 0.0, 0.0))
    radius = radius if radius is not None else kwargs.get("r", 1.0)
    height = height if height is not None else kwargs.get("depth", kwargs.get("length", 2.0))
    rot = _pick_rot(rot, kwargs)
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=height, location=loc)
    obj = bpy.context.active_object
    bpy.ops.object.shade_smooth()
    return _finalize_obj(obj, name, rot, color, glow, parent)


def add_cone(name, loc=None, radius1=None, radius2=0.0, height=None, rot=(0, 0, 0), vertices=32, color=(0.8, 0.8, 0.8), glow=0.0, parent=None, **kwargs):
    loc = loc if loc is not None else kwargs.get("location", (0.0, 0.0, 0.0))
    radius1 = radius1 if radius1 is not None else kwargs.get("radius", kwargs.get("r1", 1.0))
    radius2 = kwargs.get("r2", radius2)
    height = height if height is not None else kwargs.get("depth", kwargs.get("length", 2.0))
    rot = _pick_rot(rot, kwargs)
    bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=radius1, radius2=radius2, depth=height, location=loc)
    obj = bpy.context.active_object
    bpy.ops.object.shade_smooth()
    return _finalize_obj(obj, name, rot, color, glow, parent)


def add_sphere(name, loc=None, radius=None, color=(0.8, 0.8, 0.8), glow=0.0, parent=None, **kwargs):
    loc = loc if loc is not None else kwargs.get("location", (0.0, 0.0, 0.0))
    radius = radius if radius is not None else kwargs.get("r", 1.0)
    rot = _pick_rot((0.0, 0.0, 0.0), kwargs)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, segments=24, ring_count=16, location=loc)
    obj = bpy.context.active_object
    bpy.ops.object.shade_smooth()
    return _finalize_obj(obj, name, rot, color, glow, parent)


def add_ring(name, loc=None, major_radius=None, minor_radius=None, rot=(0, 0, 0), color=(0.8, 0.8, 0.8), glow=0.0, parent=None, **kwargs):
    loc = loc if loc is not None else kwargs.get("location", (0.0, 0.0, 0.0))
    major_radius = major_radius if major_radius is not None else kwargs.get("radius", kwargs.get("r1", 1.0))
    minor_radius = minor_radius if minor_radius is not None else kwargs.get("thickness", kwargs.get("r2", 0.1))
    rot = _pick_rot(rot, kwargs)
    bpy.ops.mesh.primitive_torus_add(
        location=loc,
        major_segments=48,
        minor_segments=16,
        major_radius=major_radius,
        minor_radius=minor_radius,
    )
    obj = bpy.context.active_object
    bpy.ops.object.shade_smooth()
    return _finalize_obj(obj, name, rot, color, glow, parent)


def add_pyramid(name, loc=None, radius=None, height=None, rot=(0, 0, 0), color=(0.8, 0.8, 0.8), glow=0.0, parent=None, **kwargs):
    loc = loc if loc is not None else kwargs.get("location", (0.0, 0.0, 0.0))
    radius = radius if radius is not None else kwargs.get("radius1", kwargs.get("size", kwargs.get("r", 1.0)))
    height = height if height is not None else kwargs.get("depth", kwargs.get("length", 2.0))
    rot = _pick_rot(rot, kwargs)
    bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=radius, radius2=0.0, depth=height, location=loc)
    obj = bpy.context.active_object
    final_rot = (rot[0], rot[1], rot[2] + math.radians(45.0))
    return _finalize_obj(obj, name, final_rot, color, glow, parent)


def _process_queue():
    while True:
        try:
            code_str, done_event, result_box = command_queue.get_nowait()
        except queue.Empty:
            break
        try:
            exec_globals = {
                "__name__": "__main__",
                "bpy": bpy,
                "math": math,
                "make_group": make_group,
                "add_box": add_box,
                "add_cylinder": add_cylinder,
                "add_cone": add_cone,
                "add_sphere": add_sphere,
                "add_ring": add_ring,
                "add_pyramid": add_pyramid,
            }
            active_groups.clear()
            jarvis_geometry.run(code_str, exec_globals)
            result_box["ok"] = True
            result_box["scene"] = jarvis_geometry.scene_summary()
        except Exception:
            result_box["ok"] = False
            result_box["error"] = traceback.format_exc()
        finally:
            done_event.set()
    return 0.05


def _handle_client(conn):
    try:
        chunks = []
        while True:
            data = conn.recv(4096)
            if not data:
                break
            chunks.append(data)
        code_str = b"".join(chunks).decode("utf-8", errors="replace").strip()
        if not code_str:
            return
        done_event = threading.Event()
        result_box = {"ok": False, "error": "Execution timed out"}
        command_queue.put((code_str, done_event, result_box))
        done_event.wait(timeout=30.0)
        conn.sendall(json.dumps(result_box).encode("utf-8"))
    except Exception:
        pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _server_loop():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen(8)
    while True:
        try:
            conn, _ = srv.accept()
            threading.Thread(target=_handle_client, args=(conn,), daemon=True).start()
        except Exception:
            break


def start_bridge():
    if not bpy.app.timers.is_registered(_process_queue):
        bpy.app.timers.register(_process_queue, first_interval=0.05, persistent=True)
    threading.Thread(target=_server_loop, daemon=True).start()


start_bridge()
