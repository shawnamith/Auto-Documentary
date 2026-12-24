# Real rigged 3D animation — first approval gate

This separate workflow tests **six seconds of genuine skeletal animation** from the Khronos Fox glTF model. The GLB has a skinned mesh, armature, and Survey/Walk/Run clips. The pipeline fails if any are missing. It never generates a cube/sphere character fallback.

**Asset:** https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/Fox

**Attribution:** Fox mesh by PixelMannen (CC0). Rigging/animation by tomkranis (CC BY 4.0); glTF conversion by AsoboStudio and scurest (CC BY 4.0). Retain these credits in video descriptions and documentation. See source LICENSE.md for definitive terms.

## Phone instructions

After merging this PR, open GitHub → Actions → Rigged Stylized 3D Motion Test → Run workflow. Download `rigged-motion-test-preview` after success and inspect the 6-second MP4 and still. **Approve the motion before building a 60-second video.**

## Quality and scope

This is a **rigging and motion validation**, not a finished human historical animation. The environment is simple; the fox asset is stylized low-poly, not photoreal. Output is 360×640, 12 fps, 6 seconds to reduce CPU cost. Later stages need licensed humanoid characters, retargetable humanoid motion clips, detailed environment packs, physically credible locomotion and camera framing, lighting upgrades, synced narration, and preview approval. Never replace missing rigged characters with primitives.

**Status:** Code added; not considered working until a real GitHub Actions run passes and the artifact is visually inspected.
