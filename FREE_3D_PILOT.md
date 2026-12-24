# Free 3D Shorts Pilot (experimental)

A phone-friendly, zero-paid-software **60-second 9:16** pilot using Gemini for six scene descriptions, Blender for procedural 3D, espeak-ng for offline narration, and FFmpeg for captions and final assembly.

## How to run from iPhone

1. Open **Actions → Free 3D Shorts Pilot → Run workflow** on `main`.
2. Choose `stage=preview`, enter a topic, and start. Requires existing `GEMINI_API_KEY` secret for the scene plan.
3. Download the `free-3d-pilot-preview` artifact. Inspect `contact_sheet.png` and six stills; check `pilot_plan.json` and narration.
4. Only after approval, run the same workflow with `stage=final` and enter the **numeric run ID** of the successful preview. The final stage reuses the approved storyboard, narration, and captions without generating a new plan.
5. Download `free-3d-pilot-final` containing `pilot_final.mp4`.

## Limitations / next milestones

This is a **procedural 3D animatic**, not production-ready character animation. Models are primitive shapes; movement is simple keyframed translation. Offline espeak-ng speech is intelligible but robotic. Captions are one ten-second block per shot, not word-aligned. The final output is **720×1280 upscale from 540×960 at 15 fps**, not native 1080p/30fps. The current pipeline has no realistic rigged characters, music licensing pipeline, sound effects, or advanced simulation.

Next steps: reusable licensed rigged GLB characters, motion clips and foot planting, real camera path interpolation, improved materials and lighting, more natural offline voice models, subtitle alignment, per-shot cached rendering, preview approval and automated quality tests. GitHub CPU render duration may be substantial; a 180-minute job timeout applies. Gemini free tier availability and GitHub Actions usage quotas are account-dependent.

The workflow must be validated with a real preview run and final run before being considered working.
