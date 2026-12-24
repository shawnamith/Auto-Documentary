"""Fail-closed rigged glTF motion test. No primitive character substitutes."""
import argparse
import math
from pathlib import Path
import bpy
from mathutils import Vector

def material(name, color, roughness=0.85):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*color,1)
    m.use_nodes=True
    bsdf=m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value=(*color,1)
    bsdf.inputs["Roughness"].default_value=roughness
    return m

def point_camera(cam, target):
    direction=Vector(target)-cam.location
    cam.rotation_euler=direction.to_track_quat("-Z","Y").to_euler()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--asset",required=True)
    ap.add_argument("--out",default="output/motion_test.mp4")
    ap.add_argument("--frames",type=int,default=72)
    ap.add_argument("--fps",type=int,default=12)
    ap.add_argument("--width",type=int,default=360)
    ap.add_argument("--height",type=int,default=640)
    args=ap.parse_args()
    asset=Path(args.asset)
    if not asset.is_file() or asset.stat().st_size < 1000:
        raise RuntimeError("Required licensed GLB asset is missing or empty; refusing primitive fallback")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=str(asset.resolve()))
    imported=list(bpy.context.scene.objects)
    armatures=[o for o in imported if o.type=="ARMATURE"]
    meshes=[o for o in imported if o.type=="MESH"]
    if not armatures or not meshes:
        raise RuntimeError("GLB must contain skinned geometry and an armature; no fallback")
    if not any(m.find_armature() for m in meshes):
        raise RuntimeError("Mesh not bound to an armature")
    actions=list(bpy.data.actions)
    if not actions:
        raise RuntimeError("No real animation actions found in GLB")
    preferred=[a for a in actions if "run" in a.name.lower()]
    if not preferred:
        preferred=[a for a in actions if "walk" in a.name.lower()]
    if not preferred:
        raise RuntimeError("No Run or Walk animation; refusing static fake movement")
    action=preferred[0]
    arm=armatures[0]
    arm.animation_data_create()
    # Blender 4.0 supports NLA strips for imported glTF actions.
    arm.animation_data.action=None
    track=arm.animation_data.nla_tracks.new()
    track.name="Licensed skeletal animation"
    strip=track.strips.new("Motion cycle",1,action)
    duration=max(1,action.frame_range[1]-action.frame_range[0])
    strip.repeat=max(1,math.ceil(args.frames/duration))
    strip.scale=1.0
    if strip.frame_end < args.frames:
        raise RuntimeError("Imported animation is too short")
    # Normalize entire imported model using evaluated mesh bounds.
    deps=bpy.context.evaluated_depsgraph_get()
    points=[]
    for obj in meshes:
        for corner in obj.bound_box:
            points.append(obj.matrix_world @ Vector(corner))
    if not points:
        raise RuntimeError("Imported asset has no geometry bounds")
    min_v=Vector(tuple(min(p[i] for p in points) for i in range(3)))
    max_v=Vector(tuple(max(p[i] for p in points) for i in range(3)))
    extent=max(max_v[i]-min_v[i] for i in range(3))
    if extent<=0:
        raise RuntimeError("Degenerate imported geometry")
    center=(min_v+max_v)/2
    root=bpy.data.objects.new("Normalized rigged asset",None)
    bpy.context.collection.objects.link(root)
    for obj in imported:
        if obj.parent is None:
            obj.parent=root
            obj.matrix_parent_inverse=root.matrix_world.inverted()
    scale=2.7/extent
    root.scale=(scale,)*3
    root.location=(-center.x*scale,-center.y*scale,-min_v.z*scale)
    # Scenic terrain is procedural, but the CHARACTER must be a real rigged asset.
    ground=material("mossy terrain",(.10,.22,.13))
    bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.06))
    bpy.context.object.name="Terrain"
    bpy.context.object.data.materials.append(ground)
    bpy.ops.object.light_add(type="AREA",location=(-4,-3,7))
    key=bpy.context.object
    key.data.energy=1100
    key.data.shape="DISK"
    key.data.size=6
    bpy.ops.object.light_add(type="AREA",location=(4,3,5))
    bpy.context.object.data.energy=750
    bpy.context.object.data.size=5
    bpy.ops.object.camera_add(location=(4,-7,3.3))
    cam=bpy.context.object
    bpy.context.scene.camera=cam
    point_camera(cam,(0,0,1.1))
    cam.data.type="ORTHO"
    cam.data.ortho_scale=5.2
    cam.location=(4,-7,3.3)
    cam.keyframe_insert(data_path="location",frame=1)
    cam.location=(3,-6,3.0)
    cam.keyframe_insert(data_path="location",frame=args.frames)
    scene=bpy.context.scene
    scene.frame_start=1
    scene.frame_end=args.frames
    scene.render.fps=args.fps
    scene.render.resolution_x=args.width
    scene.render.resolution_y=args.height
    scene.render.resolution_percentage=100
    scene.render.engine="BLENDER_EEVEE" if "BLENDER_EEVEE" in {i.identifier for i in scene.render.bl_rna.properties["engine"].enum_items} else "BLENDER_WORKBENCH"
    scene.render.image_settings.file_format="FFMPEG"
    scene.render.ffmpeg.format="MPEG4"
    scene.render.ffmpeg.codec="H264"
    scene.render.filepath=str(Path(args.out).resolve())
    Path(args.out).parent.mkdir(parents=True,exist_ok=True)
    print(f"Verified {len(meshes)} meshes, {len(armatures)} armatures, action {action.name}, {args.frames} frames",flush=True)
    bpy.ops.render.render(animation=True)

if __name__=="__main__":
    import sys
    argv=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    sys.argv=[sys.argv[0]]+argv
    main()
