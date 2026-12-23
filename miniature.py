"""Run a manual miniature film locally or through GitHub Actions."""

import asyncio, json, math, os, re, shutil, subprocess as sp, wave
from pathlib import Path
import numpy as np
from PIL import Image
from generate_doc import gemini, speak, ff, probe, RATE
from diorama import SHOTS, World

OUT = Path("miniature-output")
STORY = [
    "What if an entire army could be defeated by a single wooden bridge?",
    "Stirling, Scotland. September eleventh, twelve ninety-seven.",
    "An English army advanced toward the River Forth.",
    "Rank after rank marched toward the crossing.",
    "On the high ground, William Wallace and Andrew Moray watched with their Scottish force.",
    "Their advantage was patience.",
    "The River Forth divided the two armies.",
    "Only a narrow wooden bridge connected the banks.",
    "Just two horsemen could cross side by side.",
    "Instead of attacking immediately, the Scots waited.",
    "Hundreds of English soldiers crossed the bridge.",
    "Then the Scots struck.",
    "Scottish spearmen charged down the slope.",
    "They cut off the crossing, trapping the English advance guard against the river.",
    "Reinforcements could barely reach them.",
    "Many drowned trying to escape.",
    "The rest of the English army withdrew.",
    "The Scots held the crossing.",
    "The bridge had split one army into two.",
    "And that was the key to victory at Stirling Bridge.",
]


def story(topic):
    if topic.casefold() in (
        "stirling bridge",
        "battle of stirling bridge",
        "stirling bridge 1297",
    ):
        return list(zip(SHOTS, STORY))
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise ValueError(
            "Set GEMINI_API_KEY for custom topics, or use Stirling Bridge."
        )
    prompt = f"""Write a concise English miniature documentary about the supplied medieval battle. Topic data: {json.dumps(topic)}.
 Return JSON array of 14 to 20 objects, fields shot and line. One natural spoken sentence per line, 5 to 13 words each, about 145 words total. Start with a question, explain the decisive maneuver, end with its consequence. Avoid invented facts, quotes or troop counts. Use only appropriate shots from {SHOTS}. No consecutive repeats. Red represents advancing forces, blue defenders. valley, river, timber, riders, crossing, trap, blocked, shield, banner, bridge, sunset all show river crossings, avoid these unless relevant. keep shows a castle. cavalry and retreat use horses. ridge and watch show observers near water. march is infantry, wait and spears feature blue spearmen and charge is infantry downhill. Choose shots to match the account. If unrelated to medieval warfare return an empty list."""
    d = gemini(
        headers={"x-goog-api-key": key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        },
    )
    rows = json.loads(d["candidates"][0]["content"]["parts"][0]["text"])
    if not isinstance(rows, list) or not 14 <= len(rows) <= 20:
        raise ValueError("Expected a medieval battle with 14–20 shots.")
    plan = []
    for row in rows:
        k = row["shot"]
        line = " ".join(row["line"].split())
        if (
            k not in SHOTS
            or not 3 <= len(line.split()) <= 21
            or len(line) > 165
            or any(c in line for c in "{}\\<>")
        ):
            raise ValueError("Invalid shot or sentence")
        plan.append((k, line))
    return plan


def offline(text):
    Path("phrase.txt").write_text(text)
    if shutil.which("flite"):
        sp.run(
            ["flite", "-voice", "slt", "-f", "phrase.txt", "-o", "offline.wav"],
            check=True,
        )
        ff("-i", "offline.wav", "-ac", "1", "-ar", str(RATE), "speech.wav")
    else:
        ff(
            "-f",
            "lavfi",
            "-i",
            "flite=textfile=phrase.txt:voice=slt",
            "-ar",
            str(RATE),
            "speech.wav",
        )
    return []


def synth(plan, voice):
    pieces = []
    timeline = []
    offset = 0
    for k, line in plan:
        marks = []
        if voice == "offline":
            offline(line)
        else:
            _, marks = asyncio.run(
                asyncio.wait_for(
                    speak({"narration": line}, voice, Path(".")), timeout=48
                )
            )
        with wave.open("speech.wav", "rb") as f:
            samples = (
                np.frombuffer(f.readframes(f.getnframes()), "<i2").astype("f") / 32768
            )
        if len(samples) < RATE * 0.21 or np.std(samples) < 0.0005:
            raise RuntimeError("Silent or missing speech")
        start = offset / RATE
        samples = np.pad(samples, (0, int(0.22 * RATE)))
        pieces.append(samples)
        offset += len(samples)
        timeline.append((k, line, start, offset / RATE, marks))
    return timeline, np.concatenate(pieces)


def timing(t, ass=False):
    n = round(t * 100)
    return (
        f"0:{n // 6000:02}:{n // 100 % 60:02}.{n % 100:02}"
        if ass
        else f"00:{n // 6000:02}:{n // 100 % 60:02},{n % 100:02}0"
    )


def captions(timeline):
    style = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Voice,Lato,56,&H00FFFFFF,&H00FFFFFF,&H18110F0A,&H90000000,-1,0,0,0,100,100,0,0,1,3.3,2,5,75,100,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    cues = []
    for k, line, start, end, marks in timeline:
        words = line.split()
        weights = np.array([max(3, len(w)) for w in words])
        times = list(
            start
            + (end - start - 0.17) * np.r_[0, np.cumsum(weights[:-1])] / weights.sum()
        )
        if len(marks) == len(words) and marks[-1][0] < end - start:
            times = [start + m[0] for m in marks]
        times.append(end - 0.05)
        i = 0
        while i < len(words):
            j = min(i + 5, len(words))
            while j > i + 1 and len(" ".join(words[i:j])) > 27:
                j -= 1
            if len(words) - j == 1 and j - i >= 3:
                j -= 1
            a, b = times[i], times[j]
            txt = " ".join(words[i:j])
            cues.append(f"{len(cues) + 1}\n{timing(a)} --> {timing(b)}\n{txt}\n")
            rich = re.sub(
                r"(?i)\b(army|bridge|Scotland|rebellion|Wallace|Moray|patience|River Forth|horsemen|waited|trap|charged|crossing|river|victory|retreated|battlefield)\b",
                lambda m: r"{\1c&H83DCFF&}" + m[0] + r"{\1c&HFFFFFF&}",
                txt,
            )
            style += (
                f"Dialogue: 0,{timing(a, True)},{timing(b, True)},Voice,,0,0,0,,"
                + r"{\pos(520,1390)\fad(55,55)}"
                + rich
                + "\n"
            )
            i = j
    (OUT / "captions.srt").write_text("\n".join(cues))
    Path("voice.ass").write_text(style)


def audio(timeline, y):
    y = np.tanh(y * 0.116 / max(y.std(), 0.001))
    music = np.zeros_like(y)
    for j, (k, line, a, b, _) in enumerate(timeline):
        i, l = round(a * RATE), round(b * RATE)
        x = np.arange(l - i) / RATE
        f = [73.42, 58.27, 65.41, 55][j % 4]
        env = np.minimum(1, x / 0.4) * np.minimum(1, (b - a - x) / 0.55)
        bed = sum(
            np.sin(2 * np.pi * x * freq) for freq in (f, f * 1.5, f * 2.002, f * 3)
        )
        music[i:l] += 0.009 * env * bed + 0.068 * np.sin(
            2 * np.pi * (53 * x - 1.45 * np.exp(-27 * x))
        ) * np.exp(-4 * x)
        if k in ("riders", "retreat", "cavalry", "march", "charge", "crossing"):
            beat = x % 0.46
            for delay in (0, 0.108, 0.25):
                s = (beat - delay) % 0.46
                music[i:l] += (
                    0.036 * np.sin(2 * np.pi * 134 * s) * np.exp(-27 * s) * env
                )
    with wave.open("mix.wav", "wb") as f:
        f.setparams((1, 2, RATE, 0, "NONE", ""))
        f.writeframes((np.clip(y + music, -0.92, 0.92) * 32767).astype("<i2").tobytes())


def run():
    topic = os.getenv("TOPIC", "Stirling Bridge").strip() or "Stirling Bridge"
    preview = os.getenv("QUALITY", "preview") == "preview"
    voice = os.getenv("VOICE", "en-US-AndrewNeural")
    plan = story(topic)
    if preview:
        plan = plan[:3]
    OUT.mkdir(exist_ok=True)
    try:
        timeline, pcm = synth(plan, voice)
    except Exception as exc:
        if voice == "offline":
            raise
        print(
            "Online speech unavailable",
            type(exc).__name__,
            "using offline speech throughout.",
        )
        voice = "offline"
        timeline, pcm = synth(plan, voice)
    captions(timeline)
    audio(timeline, pcm)
    (OUT / "shots.json").write_text(
        json.dumps(
            dict(
                topic=topic,
                voice=voice,
                shots=[
                    dict(shot=k, text=line, start=a, end=b)
                    for k, line, a, b, _ in timeline
                ],
            ),
            indent=2,
        )
    )
    fps = 24 if preview else 48
    w, h = (360, 640) if preview else (1080, 1920)
    width, height = (540, 960) if preview else (1080, 1920)
    world = World(w, h)
    out = OUT / "miniature.mp4"
    grade = f"scale={width}:{height}:flags=bicubic:out_color_matrix=bt709,format=yuv420p,eq=saturation=1.15:contrast=1.046:brightness=0.013,colorbalance=bs=.045:gs=.015:rh=.058:bh=-.032,vignette=angle=PI/6,ass=voice.ass"
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-s",
        f"{w}x{h}",
        "-pixel_format",
        "rgb24",
        "-r",
        str(fps),
        "-i",
        "-",
        "-i",
        "mix.wav",
        "-filter_threads",
        "2",
        "-vf",
        grade,
        "-c:v",
        "libx264",
        "-threads",
        "3",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-movflags",
        "+faststart",
        str(out),
    ]
    sheet = Image.new("RGB", (min(len(plan), 5) * 180, math.ceil(len(plan) / 5) * 320))
    with sp.Popen(cmd, stdin=sp.PIPE) as p:
        for j, (k, line, a, b, _) in enumerate(timeline):
            print(j + 1, k, round(a, 2), line, flush=True)
            first, last = round(a * fps), round(b * fps)
            for i in range(first, last):
                frame = world.render(k, (i - first) / max(1, last - first - 1), i / fps)
                if i == (first + last) // 2:
                    sheet.paste(
                        Image.fromarray(frame).resize((180, 320)),
                        (j % 5 * 180, j // 5 * 320),
                    )
                p.stdin.write(frame)
        p.stdin.close()
        if p.wait():
            raise RuntimeError("FFmpeg render failed")
    sheet.save(OUT / "camera-sheet.jpg", quality=92)
    streams = {s["codec_type"]: s for s in probe(out)}
    v = streams["video"]
    a = streams["audio"]
    if (
        int(v["nb_frames"]) != last
        or abs(float(v["duration"]) - float(a["duration"])) > 0.09
        or int(v["width"]) != width
    ):
        raise RuntimeError("Film timing mismatch")
    decoded = sp.check_output(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            str(out),
            "-map",
            "0:a",
            "-f",
            "s16le",
            "-",
        ]
    )
    if np.frombuffer(decoded, "<i2").std() < 120:
        raise RuntimeError("Silent export")
    print(out, voice, v["duration"])


if __name__ == "__main__":
    run()
