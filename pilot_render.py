"""Render a procedural 3D animatic from a Gemini scene plan in Blender 4.x.
Stylized geometry only; no rigged models, lip sync, narration or historical likenesses.
"""
import bpy
import json
import math
import random
import sys
from pathlib import Path
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
plan_path = Path(argv[0] if argv else "output/scene_plan.json")
output = Path(argv[1] if len(argv) > 1 else "output/scene3d.mp4")
shots = json.loads(plan_path.read_text())["shots"]
import os
FPS = int(os.getenv("PILOT_FPS", "24"))
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

def mat(name, rgb):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1)
    return m

stone = mat("warm stone", (.47,.43,.38))
wood = mat("timber", (.24,.13,.07))
grass = mat("grass", (.18,.38,.17))
sand = mat("sand", (.63,.48,.27))
sea = mat("sea", (.09,.32,.48))
snow = mat("mountain rock", (.40,.45,.48))
skin = mat("skin", (.72,.46,.29))
cloth = [mat("role"+str(i), c) for i,c in enumerate(
    [(.65,.23,.16),(.20,.32,.58),(.38,.48,.24),(.50,.29,.49),(.72,.55,.19),(.27,.48,.47),(.55,.32,.19)])]

def cube(name, pos, scale, material):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    o = bpy.context.object
    o.name = name
    o.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(material)
    return o

def ball(name, pos, radius, material):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=radius, location=pos)
    o=bpy.context.object
    o.name=name
    o.data.materials.append(material)
    return o

def character(role, idx, x, y, first, last, action):
    palette = ["traveler","soldier","villager","ruler","merchant","worker","explorer"]
    material = cloth[palette.index(role)]
    root=bpy.data.objects.new(role+"_"+str(idx),None)
    bpy.context.collection.objects.link(root)
    body=cube("body", (x,y,1.05),(.55,.32,1.1),material)
    head=ball("head",(x,y,1.82),.30,skin)
    legs=[cube("leg",(x+dx,y,.30),(.18,.24,.65),wood) for dx in (-.16,.16)]
    for o in [body,head,*legs]:
        o.parent=root
        o.matrix_parent_inverse=root.matrix_world.inverted()
    root.location=(0,0,0)
    start=(x,y)
    distance=2.1 if action in ("walk","run","ride") else .3
    if action=="fight": distance=.7
    root.location=(0,0,0)
    root.keyframe_insert(data_path="location",frame=first)
    root.location=(distance, 0, 0)
    root.keyframe_insert(data_path="location",frame=last)
    for f,angle in [(first,0),(first+(last-first)//2,.16 if action!="stand" else 0),(last,0)]:
        body.rotation_euler.z=angle
        body.keyframe_insert(data_path="rotation_euler",frame=f)
    return root

def scene_objects(shot, first, last, seed):
    random.seed(seed)
    env=shot["environment"]
    ground=sea if env=="coast" else sand if env=="desert" else snow if env=="mountains" else grass
    cube("ground_"+str(seed),(0,0,-.18),(60,60,.35),ground)
    if env in ("village","city","castle"):
        count=12 if env!="castle" else 6
        for i in range(count):
            x=(i%6-2.5)*3.2
            y=5 if i<6 else -6
            h=random.uniform(2.3,5) if env=="city" else random.uniform(1.6,3.2)
            cube("building",(x,y,h/2),(2.2,2.2,h),stone)
            if env=="village":
                roof=cube("roof",(x,y,h+.25),(2.6,2.6,.45),wood)
                roof.rotation_euler.y=.12
        if env=="castle":
            cube("castle wall",(0,7,2),(20,1.4,4),stone)
    elif env in ("forest","mountains"):
        for i in range(28):
            x=random.uniform(-19,19)
            y=random.choice([-1,1])*random.uniform(5,18)
            h=random.uniform(2.4,5.2)
            if env=="forest":
                cube("tree trunk",(x,y,h/2),(.35,.35,h),wood)
                ball("canopy",(x,y,h+.6),1.35,grass)
            else:
                bpy.ops.mesh.primitive_cone_add(vertices=5, radius1=2.1, radius2=0, depth=h*2,location=(x,y,h))
                bpy.context.object.data.materials.append(snow)
    elif env=="coast":
        cube("water",(0,12,.02),(60,25,.08),sea)
        for i in range(5):
            cube("dock",(i*1.5-3,3,.2),(1.2,7,.35),wood)
    elif env=="desert":
        for i in range(12):
            x=random.uniform(-20,20)
            y=random.uniform(5,19)
            bpy.ops.mesh.primitive_uv_sphere_add(segments=12,ring_count=8,location=(x,y,.2))
            bpy.context.object.scale=(2.4,1.8,.8)
            bpy.context.object.data.materials.append(sand)
    elif env=="battlefield":
        for i in range(12):
            x=random.uniform(-18,18)
            y=random.uniform(-12,12)
            cube("banner pole",(x,y,1.5),(.1,.1,3),wood)
            cube("banner",(x+.45,y,2.4),(.8,.08,.7),cloth[i%len(cloth)])
    for i,role in enumerate(shot["characters"]):
        character(role,i,(i-(len(shot["characters"])-1)/2)*1.8,-1,first,last,shot["action"])

def camera_move(shot, first, last):
    mode=shot["camera"]
    positions={
        "wide":((13,-20,11),(11,-18,10)),
        "closeup":((3,-7,3.2),(2.5,-6,3)),
        "dolly":((9,-17,7),(4,-9,5)),
        "tracking":((-9,-11,5),(8,-11,5)),
        "crane":((4,-13,3),(4,-15,13)),
        "orbit":((-10,-12,8),(10,-12,8)),
    }
    a,b=positions[mode]
    for frame,loc in [(first,a),(last,b)]:
        cam.location=loc
        direction=Vector((0,0,1.2))-cam.location
        cam.rotation_euler=direction.to_track_quat("-Z","Y").to_euler()
        cam.keyframe_insert(data_path="location",frame=frame)
        cam.keyframe_insert(data_path="rotation_euler",frame=frame)

bpy.ops.object.camera_add()
cam=bpy.context.object
bpy.context.scene.camera=cam
bpy.ops.object.light_add(type="AREA", location=(0,-4,14))
bpy.context.object.data.energy=2400
bpy.context.object.data.shape="DISK"
bpy.context.object.data.size=12
world=bpy.context.scene.world
world.color=(.23,.28,.35)
frame=1
# Hide each shot's objects outside its assigned frame range.
for index,shot in enumerate(shots):
    first=frame
    last=first+max(2,round(float(shot["duration"])*FPS))-1
    before=set(bpy.data.objects)
    scene_objects(shot,first,last,index+17)
    for obj in set(bpy.data.objects)-before:
        obj.hide_render=True
        obj.keyframe_insert(data_path="hide_render",frame=max(0,first-1))
        obj.hide_render=False
        obj.keyframe_insert(data_path="hide_render",frame=first)
        obj.keyframe_insert(data_path="hide_render",frame=last)
        obj.hide_render=True
        obj.keyframe_insert(data_path="hide_render",frame=last+1)
    camera_move(shot,first,last)
    frame=last+1
scene=bpy.context.scene
scene.frame_start=1
scene.frame_end=frame-1
engine_ids = {item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items}
scene.render.engine = ("BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engine_ids
                       else "BLENDER_EEVEE" if "BLENDER_EEVEE" in engine_ids
                       else "BLENDER_WORKBENCH")
scene.render.resolution_x=int(os.getenv("PILOT_WIDTH", "720"))
scene.render.resolution_y=int(os.getenv("PILOT_HEIGHT", "1280"))
scene.render.resolution_percentage=100
scene.render.fps=FPS
preview = os.getenv("PILOT_PREVIEW") == "1"
if preview:
    scene.render.image_settings.file_format="PNG"
    scene.render.resolution_percentage=50
    output.mkdir(parents=True, exist_ok=True)
    for i, shot in enumerate(shots):
        first = 1 + sum(max(2, round(float(s["duration"])*FPS)) for s in shots[:i])
        scene.frame_set(first + max(1, round(float(shot["duration"])*FPS/2)))
        scene.render.filepath = str((output / f"shot_{i+1:02d}.png").resolve())
        bpy.ops.render.render(write_still=True)
    print("Preview frames saved to", output)
    sys.exit(0)
scene.render.image_settings.file_format="FFMPEG"
scene.render.ffmpeg.format="MPEG4"
scene.render.ffmpeg.codec="H264"
scene.render.filepath=str(output.resolve())
output.parent.mkdir(parents=True,exist_ok=True)
bpy.ops.render.render(animation=True)
print("Rendered",output)
