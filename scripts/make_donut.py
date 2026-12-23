import math
import random
import bmesh
import bpy
import mathutils


def build_donut_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    bpy.ops.mesh.primitive_torus_add(
        align="WORLD",
        location=(0.0, 0.0, 0.0),
        major_segments=48,
        minor_segments=24,
        major_radius=1.0,
        minor_radius=0.35,
    )
    donut = bpy.context.active_object
    donut.name = "Donut"
    bpy.ops.object.shade_smooth()

    dough_mat = bpy.data.materials.new(name="DoughMaterial")
    dough_mat.use_nodes = True
    dough_bsdf = dough_mat.node_tree.nodes.get("Principled BSDF")
    if dough_bsdf is not None:
        dough_bsdf.inputs["Base Color"].default_value = (0.68, 0.42, 0.21, 1.0)
        dough_bsdf.inputs["Roughness"].default_value = 0.65
    donut.data.materials.append(dough_mat)

    icing = donut.copy()
    icing.data = donut.data.copy()
    icing.name = "Icing"
    bpy.context.collection.objects.link(icing)

    bm = bmesh.new()
    bm.from_mesh(icing.data)
    to_delete = [v for v in bm.verts if v.co.z < -0.02]
    bmesh.ops.delete(bm, geom=to_delete, context="VERTS")
    random.seed(42)
    for v in bm.verts:
        if v.co.z < 0.08:
            angle = math.atan2(v.co.y, v.co.x)
            drip = -abs(random.uniform(0.0, 0.09)) * (0.5 + 0.5 * math.sin(angle * 7.0))
            v.co.z += drip
    bm.to_mesh(icing.data)
    bm.free()

    icing_mat = bpy.data.materials.new(name="IcingMaterial")
    icing_mat.use_nodes = True
    icing_bsdf = icing_mat.node_tree.nodes.get("Principled BSDF")
    if icing_bsdf is not None:
        icing_bsdf.inputs["Base Color"].default_value = (0.92, 0.28, 0.55, 1.0)
        icing_bsdf.inputs["Roughness"].default_value = 0.18
    icing.data.materials.clear()
    icing.data.materials.append(icing_mat)

    solidify = icing.modifiers.new(name="Solidify", type="SOLIDIFY")
    solidify.thickness = 0.035
    solidify.offset = 1.0
    bpy.context.view_layer.objects.active = icing
    bpy.ops.object.shade_smooth()

    bpy.ops.object.light_add(type="SUN", location=(4.0, -4.0, 6.0))
    sun = bpy.context.active_object
    sun.name = "SunLight"
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(45.0), math.radians(15.0), math.radians(35.0))

    bpy.ops.object.camera_add(location=(3.2, -3.2, 2.2))
    camera = bpy.context.active_object
    camera.name = "DonutCamera"
    direction = mathutils.Vector((0.0, 0.0, 0.05)) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = camera


build_donut_scene()
