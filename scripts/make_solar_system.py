import math
import random
import bpy
import mathutils


def build_solar_system():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 240
    scene.frame_set(1)

    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("SpaceWorld")
        scene.world = world
    bg_node = world.node_tree.nodes.get("Background")
    if bg_node is not None:
        bg_node.inputs[0].default_value = (0.005, 0.007, 0.018, 1.0)
        bg_node.inputs[1].default_value = 1.0

    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.1, segments=32, ring_count=16, location=(0.0, 0.0, 0.0))
    sun = bpy.context.active_object
    sun.name = "Sun"
    bpy.ops.object.shade_smooth()

    sun_mat = bpy.data.materials.new(name="SunMaterial")
    sun_nodes = sun_mat.node_tree.nodes
    sun_links = sun_mat.node_tree.links
    sun_nodes.clear()
    out_node = sun_nodes.new(type="ShaderNodeOutputMaterial")
    emit_node = sun_nodes.new(type="ShaderNodeEmission")
    emit_node.inputs["Color"].default_value = (1.0, 0.72, 0.18, 1.0)
    emit_node.inputs["Strength"].default_value = 10.0
    sun_links.new(emit_node.outputs["Emission"], out_node.inputs["Surface"])
    sun.data.materials.append(sun_mat)

    bpy.ops.object.light_add(type="POINT", location=(0.0, 0.0, 0.0))
    sun_light = bpy.context.active_object
    sun_light.name = "SunLight"
    sun_light.data.energy = 800.0
    sun_light.data.color = (1.0, 0.92, 0.8)

    ring_mat = bpy.data.materials.new(name="OrbitRingMaterial")
    ring_bsdf = ring_mat.node_tree.nodes.get("Principled BSDF")
    if ring_bsdf is not None:
        ring_bsdf.inputs["Base Color"].default_value = (0.55, 0.68, 0.9, 1.0)
        ring_bsdf.inputs["Roughness"].default_value = 0.5
        if "Emission Color" in ring_bsdf.inputs:
            ring_bsdf.inputs["Emission Color"].default_value = (0.2, 0.35, 0.6, 1.0)
            ring_bsdf.inputs["Emission Strength"].default_value = 0.8

    bright_palette = [
        (0.95, 0.42, 0.25, 1.0),
        (0.28, 0.75, 0.98, 1.0),
        (0.95, 0.78, 0.25, 1.0),
        (0.35, 0.92, 0.55, 1.0),
        (0.78, 0.45, 0.98, 1.0),
    ]
    orbit_distances = [2.2, 3.4, 4.7, 6.1, 7.6]

    random.seed(11)
    for idx in range(5):
        orbit_distance = orbit_distances[idx] + random.uniform(-0.15, 0.15)
        planet_radius = random.uniform(0.26, 0.5)
        planet_color = bright_palette[idx]

        bpy.ops.mesh.primitive_torus_add(
            location=(0.0, 0.0, 0.0),
            major_segments=96,
            minor_segments=12,
            major_radius=orbit_distance,
            minor_radius=0.025,
        )
        ring = bpy.context.active_object
        ring.name = f"OrbitRing_{idx + 1}"
        ring.data.materials.append(ring_mat)

        pivot = bpy.data.objects.new(f"PlanetPivot_{idx + 1}", None)
        bpy.context.collection.objects.link(pivot)
        pivot.location = (0.0, 0.0, 0.0)

        start_angle = random.uniform(0.0, 2.0 * math.pi)
        speed_turns = max(1, 5 - idx)
        pivot.rotation_euler = (0.0, 0.0, start_angle)
        pivot.keyframe_insert(data_path="rotation_euler", index=2, frame=1)
        pivot.rotation_euler = (0.0, 0.0, start_angle + 2.0 * math.pi * speed_turns)
        pivot.keyframe_insert(data_path="rotation_euler", index=2, frame=240)
        if pivot.animation_data and pivot.animation_data.action:
            action = pivot.animation_data.action
            slot = pivot.animation_data.action_slot
            for layer in action.layers:
                for strip in layer.strips:
                    for channelbag in strip.channelbags:
                        if slot is None or channelbag.slot_handle == slot.handle:
                            for fcurve in channelbag.fcurves:
                                for kp in fcurve.keyframe_points:
                                    kp.interpolation = "LINEAR"

        bpy.ops.mesh.primitive_uv_sphere_add(
            radius=planet_radius,
            segments=24,
            ring_count=16,
            location=(orbit_distance, 0.0, 0.0),
        )
        planet = bpy.context.active_object
        planet.name = f"Planet_{idx + 1}"
        bpy.ops.object.shade_smooth()
        planet.parent = pivot

        p_mat = bpy.data.materials.new(name=f"PlanetMaterial_{idx + 1}")
        p_bsdf = p_mat.node_tree.nodes.get("Principled BSDF")
        if p_bsdf is not None:
            p_bsdf.inputs["Base Color"].default_value = planet_color
            p_bsdf.inputs["Roughness"].default_value = 0.45
        planet.data.materials.append(p_mat)

    bpy.ops.object.camera_add(location=(11.5, -11.5, 8.8))
    camera = bpy.context.active_object
    camera.name = "SolarCamera"
    camera.data.lens = 32.0
    direction = mathutils.Vector((0.0, 0.0, 0.0)) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera


build_solar_system()
