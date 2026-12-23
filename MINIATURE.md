# Miniature 3D

Open [Miniature 3D in Actions](https://github.com/shawnamith/Auto-Documentary/actions/workflows/miniature-3d.yml). Select **Run workflow**, use **main**, and leave **Stirling Bridge** selected for a first run. Choose **preview** to render the first three shots. Choose **full** for a complete film. Download the ZIP from the completed run under **Artifacts** within seven days.

The built-in script needs no key. For another medieval battle, enter its name and configure the repository Actions secret GEMINI_API_KEY. Check the generated account for historical accuracy. The generator uses a fixed medieval model set. Custom topics change the narration and selection of camera shots, not costumes, geography or the underlying model library. Red represents the advancing force and blue the defenders. The existing Auto documentary workflow is independent.

The renderer builds a new film with Mesa, animated 3D models and a synthesized score. Preview exports 540 × 960 at 24 fps. Full exports 1080 × 1920 at 48 fps. Output includes miniature.mp4, captions.srt, shots.json and a camera contact sheet. Each camera shot follows its spoken line. Online speech uses Edge TTS. If it fails, the entire film switches to a consistent offline Flite voice with approximate phrase timings. Choosing offline skips Edge entirely. The voice used is recorded in shots.json.

No original voice recording or finished film is included. Public repository runs, logs, topics and artifacts may be visible to others. Do not enter secrets as inputs. Full CPU renders consume more runner time than previews.

## Local Ubuntu run

Use Python 3.12 in a virtual environment. Install the apt packages from the workflow, then run from the repository root in a clean checkout.

```bash
python -m pip install -r requirements-miniature.txt
LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless QUALITY=preview VOICE=offline python -u miniature.py
```

For a full render change QUALITY to full. To author a new fixed script without an API, edit STORY in miniature.py, preserving one line per entry in SHOTS in diorama.py. Change the preset topic test accordingly.
