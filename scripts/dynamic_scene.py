import bpy

for obj in bpy.data.objects:
    if obj.name in ["Cube"]:
        bpy.data.objects.remove(obj)
