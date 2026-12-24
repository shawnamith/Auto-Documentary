"""Prepare a 60-second narrated short from the topic-driven scene plan using offline espeak-ng."""
import argparse
import json
import re
import subprocess
from pathlib import Path

def run(*args):
    subprocess.run(args, check=True)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--plan", default="output/pilot_plan.json")
    p.add_argument("--output", default="output")
    args = p.parse_args()
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    shots = plan["shots"]
    # 6 shots x 10 seconds: deterministic, repeatable voice/caption alignment.
    if len(shots) != 6:
        raise ValueError("Pilot requires exactly six shots")
    srt = []
    concat = []
    elapsed = 0
    for i, shot in enumerate(shots):
        text = re.sub(r"\\s+", " ", shot.get("description", "").strip())
        if not text:
            text = f"At {shot['location_name']}, the story unfolds."
        # Keep captions and spoken words identical.
        text = " ".join(text.split()[:22]).rstrip(" ,;:") + "."
        shot["description"] = text
        shot["duration"] = 10
        wav = out / f"voice_{i:02d}.wav"
        audio = out / f"voice_{i:02d}.m4a"
        run("espeak-ng", "-v", "en-us", "-s", "165", "-w", str(wav), text)
        # Speed up overly long speech before padding; avoid clipping.
        run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav),
            "-af", "atempo=1.35,apad", "-t", "10", "-ar", "48000", "-ac", "1", "-c:a", "aac", str(audio))
        concat.append(f"file '{audio.resolve()}'")
        def stamp(seconds):
            ms = int(round(seconds * 1000))
            return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
        srt.append(f"{i+1}\\n{stamp(elapsed)} --> {stamp(elapsed+10)}\\n{text}\\n")
        elapsed += 10
    (out / "voice_concat.txt").write_text("\\n".join(concat)+"\\n")
    run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
        "-i", str(out / "voice_concat.txt"), "-c:a", "aac", str(out / "narration.m4a"))
    (out / "captions.srt").write_text("\\n".join(srt), encoding="utf-8")
    Path(args.plan).write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print("Prepared six ten-second shots, offline narration, and SRT")

if __name__ == "__main__":
    main()
