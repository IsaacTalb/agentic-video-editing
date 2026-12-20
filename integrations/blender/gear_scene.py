"""Source-only trusted Blender scene. Invoke through run_gear_demo.py."""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def orient(obj, target):
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()


def mat(name, rgb, metallic=0, roughness=.41):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*rgb,1)
    m.use_nodes=True
    bsdf=m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value=(*rgb,1)
    bsdf.inputs["Metallic"].default_value=metallic
    bsdf.inputs["Roughness"].default_value=roughness
    return m


def gear(name, tooth_count, pitch_radius, x, start, turns, material, mark_material):
    n=tooth_count*4
    nodes=[]
    for z in (0,.34):
        for i in range(n):
            angle=2*math.pi*i/n
            radius=pitch_radius*(1.075 if i%4 in (1,2) else .925)
            nodes.append((radius*math.cos(angle),radius*math.sin(angle),z))
    faces=[tuple(reversed(range(n))),tuple(range(n,n*2))]
    for i in range(n):
        j=(i+1)%n
        faces.append((i,j,n+j,n+i))
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(nodes,[],faces)
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    bpy.context.collection.objects.link(obj)
    obj.location=(x,0,.18)
    obj.data.materials.append(material)
    bevel=obj.modifiers.new("Edge highlights","BEVEL")
    bevel.width=.032
    bevel.segments=3
    obj.modifiers.new("Weighted face normals","WEIGHTED_NORMAL")
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,radius=pitch_radius*.08)
    mark=bpy.context.object
    mark.name=f"{tooth_count}-tooth index marker"
    mark.parent=obj
    mark.location=(pitch_radius*.66,0,.34)
    mark.scale.z=.28
    mark.data.materials.append(mark_material)
    for frame, angle in ((1,start),(49,start+turns*2*math.pi)):
        obj.rotation_euler.z=angle
        obj.keyframe_insert(data_path="rotation_euler",index=2,frame=frame)
    for curve in obj.animation_data.action.fcurves:
        for point in curve.keyframe_points:
            point.interpolation="LINEAR"
    obj["teeth"]=tooth_count
    obj["pitch_radius"]=pitch_radius
    obj["turns_over_2_seconds"]=turns
    return obj


def label(txt, x, y, material):
    data=bpy.data.curves.new(txt,"FONT")
    data.body=txt
    data.size=.31
    data.align_x="CENTER"
    data.align_y="CENTER"
    obj=bpy.data.objects.new(txt,data)
    bpy.context.collection.objects.link(obj)
    obj.location=(x,y,.005)
    data.materials.append(material)


def make(output):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.engine="CYCLES"
    scene.cycles.device="CPU"
    scene.cycles.samples=12
    scene.cycles.use_denoising=False  # Portable CPU builds may lack OpenImageDenoise.
    scene.render.threads_mode="FIXED"
    scene.render.threads=4
    scene.render.resolution_x=360
    scene.render.resolution_y=640
    scene.render.resolution_percentage=100
    scene.render.fps=24
    scene.frame_start=1
    scene.frame_end=48
    scene.world=bpy.data.worlds.new("Blue studio")
    scene.world.use_nodes=True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value=(.13,.20,.28,1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value=.34
    white=mat("Warm porcelain",(.96,.87,.68),.08)
    teal=mat("Mint lacquer",(.08,.70,.54),.28)
    orange=mat("Apricot lacquer",(.91,.32,.18),.28)
    floor=mat("Matte midnight blue",(.028,.056,.094))
    driver=gear("12 teeth / driver",12,1,-1.72,0,2,teal,white)
    driven=gear("24 teeth / driven",24,2,1.28,math.pi+math.pi/24,-1,orange,white)
    bpy.ops.mesh.primitive_plane_add(size=200)
    bpy.context.object.name="Ground"
    bpy.context.object.data.materials.append(floor)
    label("12 TEETH", -1.72,-2.45,white)
    label("24 TEETH", 1.28,-2.45,white)
    label("2  TO  1", 0,2.75,white)
    for name, loc, power, radius, color in (
        ("Key",(-3.2, -3.3, 5.2),700,4,(.74,.85,1)),
        ("Fill",(3, -1.4, 4.5),470,5,(1,.76,.61)),
        ("Rim",(0,4.5,3.5),550,3,(.59,.74,1)),
    ):
        lamp=bpy.data.lights.new(name,"AREA")
        lamp.energy=power
        lamp.shape="DISK"
        lamp.size=radius
        lamp.color=color
        obj=bpy.data.objects.new(name,lamp)
        bpy.context.collection.objects.link(obj)
        obj.location=loc
        orient(obj,(0,0,0))
    camera=bpy.data.objects.new("Gear comparison",bpy.data.cameras.new("Gear comparison"))
    bpy.context.collection.objects.link(camera)
    camera.location=(0,-3.8,10)
    orient(camera,(.25,0,.12))
    camera.data.type="ORTHO"
    camera.data.ortho_scale=12.3
    scene.camera=camera
    measured=[]
    for current in (1,49):
        scene.frame_set(current)
        measured.append([obj.rotation_euler.z for obj in (driver,driven)])
    turns=[(end-start)/(2*math.pi) for start,end in zip(*measured)]
    if abs(turns[0]-2)>1e-6 or abs(turns[1]+1)>1e-6:
        raise RuntimeError("Gear keyframes did not produce the expected opposite 2:1 ratio.")
    scene.frame_set(20)
    scene.render.image_settings.file_format="PNG"
    scene.render.filepath="//gear-preview.png"
    bpy.ops.wm.save_as_mainfile(filepath=str(output/"gear-study.blend"))
    bpy.ops.render.render(write_still=True)
    (output/"gear-study.json").write_text(json.dumps({
        "teeth":[12,24],"turns":[round(turn,5) for turn in turns],
        "geometry":"stylized (no collision or physical simulation)",
        "fps":24,"spanFrames":[1,49],"previewFrame":20,"renderDevice":"CPU",
        "blenderVersion":list(bpy.app.version)
    },indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    make(a.output.resolve())
