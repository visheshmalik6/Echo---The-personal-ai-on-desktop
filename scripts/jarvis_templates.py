import re

ROBOT = """
import bpy
n = sum(o.type == "EMPTY" and o.name.split(".")[0] == "robot" for o in bpy.data.objects)
x = n * 1.8
g = make_group("robot")
metal = (0.45, 0.5, 0.55)
dark = (0.08, 0.09, 0.1)
accent = (0.9, 0.35, 0.05)
def box(name, loc, size, color):
    add_box(name, loc=(loc[0] + x, loc[1], loc[2]), size=size, color=color, parent=g)
def ball(name, loc, radius, color, glow=0.0):
    add_sphere(name, loc=(loc[0] + x, loc[1], loc[2]), radius=radius, color=color, glow=glow, parent=g)
def rod(name, loc, radius, height, color):
    add_cylinder(name, loc=(loc[0] + x, loc[1], loc[2]), radius=radius, height=height, color=color, parent=g)
for side, s in (("left", -1), ("right", 1)):
    box("robot_foot_" + side, (s * 0.18, -0.06, 0.06), (0.26, 0.4, 0.12), dark)
    box("robot_leg_" + side, (s * 0.18, 0, 0.49), (0.2, 0.22, 0.76), metal)
    ball("robot_shoulder_" + side, (s * 0.44, 0, 1.5), 0.13, accent)
    rod("robot_arm_" + side, (s * 0.49, 0, 1.17), 0.08, 0.64, metal)
    ball("robot_hand_" + side, (s * 0.49, 0, 0.82), 0.11, dark)
    ball("robot_eye_" + side, (s * 0.1, -0.19, 1.95), 0.055, (0.1, 0.8, 1.0), 4.0)
box("robot_hips", (0, 0, 0.93), (0.62, 0.32, 0.16), dark)
box("robot_torso", (0, 0, 1.32), (0.72, 0.42, 0.66), metal)
box("robot_chest_panel", (0, -0.215, 1.38), (0.32, 0.04, 0.22), accent)
rod("robot_neck", (0, 0, 1.69), 0.09, 0.14, dark)
box("robot_head", (0, 0, 1.92), (0.46, 0.38, 0.34), metal)
rod("robot_antenna", (0, 0, 2.18), 0.018, 0.2, dark)
ball("robot_antenna_tip", (0, 0, 2.31), 0.05, (1.0, 0.1, 0.05), 3.0)
"""

CAMPFIRE = """
import bpy
import math
n = sum(o.type == "EMPTY" and o.name.split(".")[0] == "campfire" for o in bpy.data.objects)
x = n * 1.8
g = make_group("campfire")
for i in range(11):
    a = math.tau * i / 11
    add_sphere("campfire_stone", loc=(x + 0.66 * math.cos(a), 0.66 * math.sin(a), 0.12), radius=0.12, color=(0.22, 0.22, 0.24), parent=g)
for i, (dx, dy, z, turn) in enumerate(((0, -0.2, 0.09, 0), (0, 0.2, 0.09, 0), (-0.2, 0, 0.25, 90), (0.2, 0, 0.25, 90))):
    add_cylinder("campfire_log", loc=(x + dx, dy, z), radius=0.09, height=0.85, rot=(0, math.radians(90), math.radians(turn)), color=(0.16, 0.06, 0.02), parent=g)
for dx, dy, radius, height, color in (
    (0.0, 0.02, 0.22, 0.85, (1.0, 0.16, 0.0)),
    (0.17, -0.04, 0.12, 0.55, (1.0, 0.05, 0.0)),
    (-0.17, 0.02, 0.12, 0.6, (1.0, 0.3, 0.0)),
    (0.02, -0.17, 0.12, 0.45, (1.0, 0.65, 0.02)),
):
    add_cone("campfire_flame", loc=(x + dx, dy, 0.18 + height / 2), radius1=radius, radius2=0.0, height=height, color=color, glow=2.0, parent=g)
"""

TEMPLATES = {"robot": ROBOT, "campfire": CAMPFIRE}


def template_code(request):
    match = re.fullmatch(
        r"\s*(?:(?:build|make|create|add)\s+)?(?:(?:a|an|another)\s+)?(robot|campfire|camp fire)[\s.!]*",
        request.lower(),
    )
    return TEMPLATES[match.group(1).replace(" ", "")] if match else None
