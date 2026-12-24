"""Eight-second medieval village human-rig motion proof. Fail closed on absent rig/animation."""
import argparse, math, sys
from pathlib import Path
import bpy
from mathutils import Vector

def mat(name, rgb):
 m=bpy.data.materials.new(name); m.diffuse_color=(*rgb,1); return m
def cube(name,loc,scale,material):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc); o=bpy.context.object;o.name=name;o.dimensions=scale;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);o.data.materials.append(material);return o
def aim(o,target): o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
def main():
 p=argparse.ArgumentParser();p.add_argument('--asset',required=True);p.add_argument('--out',default='output/medieval_motion.mp4');p.add_argument('--frames',type=int,default=120);p.add_argument('--fps',type=int,default=15);a=p.parse_args()
 if not Path(a.asset).is_file():raise RuntimeError('Missing licensed humanoid asset; no primitive fallback')
 bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
 bpy.ops.import_scene.gltf(filepath=str(Path(a.asset).resolve()))
 imported=list(bpy.context.scene.objects);arms=[o for o in imported if o.type=='ARMATURE'];meshes=[o for o in imported if o.type=='MESH']
 if not arms or not meshes or not any(o.find_armature() for o in meshes):raise RuntimeError('Skinned human rig required; no fallback')
 actions=list(bpy.data.actions)
 if not actions:raise RuntimeError('Real skeletal motion clip required; no fallback')
 arm=arms[0];arm.animation_data_create()
 # glTF import normally wires its own NLA actions; preserve them if present.
 tracks=arm.animation_data.nla_tracks
 if not len(tracks):
  action=actions[0];arm.animation_data.action=None;t=tracks.new();s=t.strips.new('Imported motion',1,action);s.repeat=math.ceil(a.frames/max(1,action.frame_range[1]-action.frame_range[0]))
 # Human skeleton movement must vary across frames, not just move a root transform.
 scene=bpy.context.scene;scene.frame_set(1);bone=next((b for b in arm.pose.bones if b.name.lower() not in ('root','armature')),None)
 if bone is None:raise RuntimeError('No pose bones to animate')
 first=bone.matrix.copy();scene.frame_set(10);second=bone.matrix.copy()
 if all(abs(first[i][j]-second[i][j])<1e-6 for i in range(4) for j in range(4)):
  raise RuntimeError('Rig pose unchanged between frames: no genuine motion')
 points=[o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
 lo=Vector(tuple(min(v[i] for v in points) for i in range(3)));hi=Vector(tuple(max(v[i] for v in points) for i in range(3)))
 size=max(hi[i]-lo[i] for i in range(3))
 if size<=0:raise RuntimeError('Invalid character bounds')
 root=bpy.data.objects.new('Rigged human - not procedural',None);scene.collection.objects.link(root)
 for o in imported:
  if o.parent is None:o.parent=root
 factor=2.4/size;root.scale=(factor,)*3;root.location=(-factor*(hi.x+lo.x)/2,-factor*(hi.y+lo.y)/2,-factor*lo.z)
 road=mat('earth cobblestone',(.28,.25,.22));wood=mat('dark oak',(.22,.12,.07));plaster=mat('warm plaster',(.65,.54,.39));roof=mat('terracotta tiles',(.37,.13,.11));grass=mat('meadow',(.14,.27,.12));stone=mat('stone',(.38,.39,.36))
 cube('Village ground',(0,0,-.18),(40,40,.3),grass);cube('Cobblestone road',(0,0,-.01),(4,24,.05),road)
 # Village geometry: architecture may be procedural; human character may not.
 for side in [-1,1]:
  for i in range(5):
   y=-8+i*4.0;x=side*(4.1+(i%2)*.7)
   cube('Timber framed cottage', (x,y,1.45),(3.0,2.8,2.9),plaster)
   cube('Roof',(x,y,3.12),(3.6,3.4,.55),roof)
   for dx in [-1.2,1.2]:
    cube('Oak corner post',(x+dx,y,1.5),(.16,2.8,3),wood)
   cube('Wooden lintel',(x,y-1.45,2.5),(3,.18,.16),wood)
   cube('Wooden door',(x,y-1.47,.8),(.7,.1,1.6),wood)
   cube('Stone chimney',(x+.9,y+.7,3.7),(.5,.5,1.7),stone)
 for i in range(24):
  x=(-1 if i%2 else 1)*(1.4+(i%3)*.25);y=-10+i*.85
  cube('Road paving',(x,y,.035),(.5,.6,.07),stone)
 world=bpy.data.world;world.color=(.16,.19,.25)
 bpy.ops.object.light_add(type='AREA',location=(-3,-4,8));bpy.context.object.data.energy=1250;bpy.context.object.data.size=7
 bpy.ops.object.light_add(type='AREA',location=(4,2,6));bpy.context.object.data.energy=850;bpy.context.object.data.size=5
 bpy.ops.object.camera_add(location=(5,-8,3.5));cam=bpy.context.object;scene.camera=cam;aim(cam,(0,0,1.45));cam.data.type='ORTHO';cam.data.ortho_scale=5.7
 cam.keyframe_insert(data_path='location',frame=1);cam.location=(3.6,-6.7,3.2);cam.keyframe_insert(data_path='location',frame=a.frames)
 scene.frame_start=1;scene.frame_end=a.frames;scene.render.fps=a.fps;scene.render.resolution_x=360;scene.render.resolution_y=640;scene.render.resolution_percentage=100
 scene.render.engine='BLENDER_EEVEE';scene.render.image_settings.file_format='FFMPEG';scene.render.ffmpeg.format='MPEG4';scene.render.ffmpeg.codec='H264'
 Path(a.out).parent.mkdir(parents=True,exist_ok=True);scene.render.filepath=str(Path(a.out).resolve())
 print('Validated actual humanoid skinned mesh and changing bone pose; rendering',flush=True)
 bpy.ops.render.render(animation=True)
if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [];sys.argv=[sys.argv[0]]+args;main()
