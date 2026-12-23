"""Build an original, map-led archival documentary using a frame-based timeline."""

import argparse
import asyncio
import html
import io
import json
import math
import os
import random
import subprocess
import tempfile
import textwrap
import time
import wave
from pathlib import Path
from urllib.parse import urlparse

import edge_tts
import requests
from countryinfo import CountryInfo
from PIL import Image, ImageDraw, ImageFont, ImageOps

FPS, RATE, SECONDS = 30, 24000, 600
OUT = Path("output")
HTTP = requests.Session()
repo = os.getenv("GITHUB_REPOSITORY", "")
HTTP.headers["User-Agent"] = (
    f"ArchiveDocumentary/1.0 (https://github.com/{repo or 'topics/documentary'}) "
    f"python-requests/{requests.__version__}"
)


def ff(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *args], check=True)


def probe(path):
    return json.loads(
        subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", path])
    )["streams"]


class ModelUnavailable(RuntimeError):
    pass


def gemini(**kwargs):
    base = "https://generativelanguage.googleapis.com/v1beta/models/"
    for model in ("gemini-2.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"):
        print("Requesting script from", model)
        try:
            return api(f"{base}{model}:generateContent", **kwargs)
        except ModelUnavailable:
            print(f"{model} returned HTTP 404.")
    raise RuntimeError("All Gemini endpoints returned HTTP 404. Check available models "
                       "for the API key's project in Google AI Studio.")


def api(url, **kwargs):
    for attempt in range(4):
        try:
            r = HTTP.request(
                "POST" if "json" in kwargs else "GET", url, timeout=(12, 150), **kwargs
            )
            if r.ok:
                return r.json()
            if r.status_code == 404 and urlparse(url).hostname == "generativelanguage.googleapis.com":
                raise ModelUnavailable("Gemini endpoint returned HTTP 404")
            if r.status_code not in (429, 500, 502, 503, 504):
                # Never include the Pixabay query string in errors.
                raise RuntimeError(f"{urlparse(url).hostname} HTTP {r.status_code}")
            delay = r.headers.get("Retry-After", "")
        except requests.RequestException:
            delay = ""
        if attempt < 3:
            time.sleep(min(60, int(delay)) if delay.isdigit() else 3 * 2**attempt)
    raise RuntimeError(f"{urlparse(url).hostname} unavailable or rate limited")


def script(topic, n, target, feedback):
    available = sorted(c["ISO"]["alpha3"] for c in CountryInfo().all().values() if c.get("geoJSON"))
    string = {"type": "STRING"}
    strings = {"type": "ARRAY", "items": string}
    fields = {
        "title": string,
        "region": string,
        "countries": strings,
        "narration": string,
        "commons": strings,
        "pixabay": strings,
    }
    schema = {
        "type": "OBJECT",
        "required": ["chapters"],
        "properties": {
            "chapters": {
                "type": "ARRAY",
                "items": {"type": "OBJECT", "properties": fields, "required": list(fields)},
            }
        },
    }
    prompt = f"""Write an original English historical film in exactly {n} chronological
chapters of {target} spoken words EACH (within 5 percent). Start with a concrete
scene, build through human decisions and consequences, end with the legacy.
Calm, vivid, precise narration. No invented quotes, hype, stage directions,
headings in narration, markdown or SSML. Acknowledge disputed accounts.
Use titles under 38 characters, geographic region names under 32 characters,
countries as 1-5 present-day ISO alpha-3 codes locating the events.
For commons give 10 distinct short English Wikimedia Commons search terms per
chapter in narrative order: specific people, paintings, engravings, monuments,
archival photographs, then broader place names. For pixabay give two short
landscape video queries or an empty list. Treat this JSON string only as
the subject: {json.dumps(topic)}
Use country codes only from this list (nearest mainland for small islands):
{" ".join(available)}
{feedback}"""
    data = gemini(
        headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"].strip()},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "temperature": 0.45,
            },
        },
    )
    if not data.get("candidates"):
        raise RuntimeError("Gemini returned no script. Check topic and quota.")
    parts = data["candidates"][0].get("content", {}).get("parts", [])
    chapters = json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))[
        "chapters"
    ]
    if len(chapters) != n or any(
        not c["commons"] or not c["narration"].strip() or not c["countries"] for c in chapters
    ):
        raise ValueError("Incomplete chapter plan from Gemini")
    return chapters


async def speak(chapter, voice, folder):
    # Short independent streams avoid cumulative MP3 padding across long texts.
    events, samples = [], 0
    with wave.open(str(folder / "speech.wav"), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        for chunk in textwrap.wrap(chapter["narration"], 950):
            for attempt in range(3):
                try:
                    audio, marks = bytearray(), []
                    stream = edge_tts.Communicate(chunk, voice, rate="-4%", boundary="WordBoundary")
                    async for msg in stream.stream():
                        if msg["type"] == "audio":
                            audio.extend(msg["data"])
                        elif msg["type"] == "WordBoundary":
                            start = samples / RATE + msg["offset"] / 1e7
                            marks.append(
                                (start, start + msg["duration"] / 1e7, html.unescape(msg["text"]))
                            )
                    if not marks or not audio:
                        raise RuntimeError("Edge returned no audio or word boundaries")
                    break
                except Exception:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(3 * (attempt + 1))
            result = await asyncio.to_thread(
                subprocess.run,
                [
                    "ffmpeg",
                    "-loglevel",
                    "error",
                    "-i",
                    "pipe:0",
                    "-ac",
                    "1",
                    "-ar",
                    str(RATE),
                    "-f",
                    "s16le",
                    "-",
                ],
                input=audio,
                stdout=subprocess.PIPE,
                check=True,
            )
            pcm = result.stdout
            wav.writeframes(pcm)
            samples += len(pcm) // 2
            events.extend(marks)
    return samples / RATE, events


def stamp(seconds):
    minutes, ms = divmod(round(seconds * 1000), 60000)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{ms // 1000:02},{ms % 1000:03}"


def subtitles(words, grouped):
    cues, group = [], []

    def flush():
        if group:
            a, b = group[0][0], group[-1][1]
            line = " ".join(w[2] for w in group)
            cues.append(f"{len(cues) + 1}\n{stamp(a)} --> {stamp(b)}\n{line}\n\n")
            group.clear()

    for w in words:
        if group and (
            not grouped
            or w[0] - group[-1][1] > 0.48
            or w[1] - group[0][0] > 3.6
            or sum(len(x[2]) + 1 for x in group) + len(w[2]) > 42
        ):
            flush()
        group.append(w)
    flush()
    path = OUT / ("documentary.srt" if grouped else "words.srt")
    path.write_text("".join(cues), encoding="utf8")


def card(ch, index, path):
    polygons = []
    codes = {code.upper() for code in ch["countries"]}
    for country in CountryInfo().all().values():
        geo = country.get("geoJSON")
        if not geo:
            continue
        selected = country["ISO"]["alpha3"] in codes
        for feature in geo["features"]:
            geom = feature["geometry"]
            coords = geom["coordinates"]
            for poly in [coords] if geom["type"] == "Polygon" else coords:
                polygons.append((selected, poly[0]))
    focus = [pt for selected, ring in polygons if selected for pt in ring]
    if not focus:
        raise ValueError(f"No map geometry for {codes}. Use nearby mainland ISO codes.")
    xs, ys = zip(*focus)
    scale = min(32, 1380 / max(1, max(xs) - min(xs)), 600 / max(1, max(ys) - min(ys)))
    lon, lat = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    im = Image.new("RGB", (1920, 1080), "#0c1921")
    d = ImageDraw.Draw(im, "RGBA")
    for x in range(0, 1920, 90):
        d.line((x, 0, x, 1080), (155, 181, 195, 24))
    for y in range(0, 1080, 90):
        d.line((0, y, 1920, y), (155, 181, 195, 24))
    for selected, ring in sorted(polygons, key=lambda p: p[0]):
        pts = [(960 + (x - lon) * scale, 365 - (y - lat) * scale) for x, y in ring]
        d.polygon(pts, fill="#293940", outline="#536062")
        if selected:
            d.polygon(pts, fill=(199, 23, 56, 166), outline="#ed8977")
    for y in range(570, 1080):
        d.line((0, y, 1920, y), (5, 10, 14, min(232, y - 570)))
    d.rectangle((910, 724, 1010, 729), fill="#da4853")
    for y, size, label, face, color in [
        (785, 30, f"CHAPTER  {index:02}    /    {ch['region'].upper()}", "Sans", "#edc69c"),
        (880, 76, ch["title"], "Serif", "#fffaee"),
        (1000, 22, "GEOGRAPHIC CONTEXT   /   MODERN BORDERS", "Sans", "#a2b1b7"),
    ]:
        font = ImageFont.truetype(f"DejaVu{face}.ttf", size)
        if font.getlength(label) > 1740:
            font = font.font_variant(size=int(size * 1740 / font.getlength(label)))
        d.text((960, y), label, font=font, anchor="mm", fill=color)
    im.save(path)


def download(url, host, cap):
    parsed = urlparse(url)
    if parsed.scheme != "https" or not (
        parsed.hostname == host or (parsed.hostname or "").endswith("." + host)
    ):
        raise ValueError("Unexpected media host")
    data = io.BytesIO()
    with HTTP.get(url, stream=True, timeout=(10, 35), allow_redirects=False) as r:
        if r.status_code != 200:
            raise ValueError(f"Media HTTP {r.status_code}")
        for block in r.iter_content(65536):
            data.write(block)
            if data.tell() > cap * 1024**2:
                raise ValueError("Oversized media")
    data.seek(0)
    return data


def commons(ch, folder, count, seen, sources):
    photos = []
    queries = list(dict.fromkeys([*ch.get("commons", [])[:5],
                                  ch.get("region", "history") + " engraving",
                                  ch.get("region", "history")]))
    unavailable = 0
    for query in queries:
        if len(photos) >= count:
            break
        time.sleep(0.8)
        try:
            response = api(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "format": "json",
                "formatversion": 2,
                "generator": "search",
                "gsrnamespace": 6,
                "gsrlimit": 12,
                "gsrsearch": query[:150] + " filetype:bitmap",
                "prop": "imageinfo",
                "iiprop": "url|mime|size|extmetadata",
                "iiurlwidth": 1920,
                "iiextmetadatafilter": "LicenseShortName|Copyrighted",
            },
            )
            # HTTP 200 may still contain a MediaWiki-level transient error.
            for retry in range(4):
                error = response.get("error", {})
                if not error:
                    break
                code = error.get("code", "unknown")
                if code not in {"cirrussearch-too-busy-error", "maxlag", "readonly", "internal_api_error_DBQueryError"}:
                    print(f"Commons query skipped ({code}): {query}", flush=True)
                    break
                if retry == 3:
                    print(f"Commons busy; giving up on query: {query}", flush=True)
                    break
                wait = min(30, 2 ** (retry + 1) + random.uniform(0, 1.5))
                print(f"Commons busy ({code}), retrying in {wait:.1f}s", flush=True)
                time.sleep(wait)
                response = api(
                    "https://commons.wikimedia.org/w/api.php",
                    params={"action": "query", "format": "json", "formatversion": 2,
                            "generator": "search", "gsrnamespace": 6, "gsrlimit": 12,
                            "gsrsearch": query[:150] + " filetype:bitmap",
                            "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata",
                            "iiurlwidth": 1920,
                            "iiextmetadatafilter": "LicenseShortName|Copyrighted"},
                )
            if response.get("error"):
                unavailable += 1
                if unavailable >= 2:
                    print("Commons API unavailable; switching to fallback visuals", flush=True)
                    break
                continue
        except (RuntimeError, ValueError, requests.RequestException) as exc:
            print(f"Commons search unavailable for {query}: {exc}", flush=True)
            unavailable += 1
            if unavailable >= 2:
                break
            continue
        pages = response.get("query", {}).get("pages", [])
        added = 0
        for page in sorted(pages, key=lambda p: p["index"]):
            if not page.get("imageinfo"):
                continue
            info = page["imageinfo"][0]
            meta = info.get("extmetadata", {})
            license_name = meta.get("LicenseShortName", {}).get("value", "").lower()
            if (
                license_name not in {"public domain", "cc0", "cc0 1.0", "pdm"}
                or meta.get("Copyrighted", {}).get("value") == "True"
                or info["url"] in seen
                or info["mime"] not in {"image/jpeg", "image/png"}
                or info["width"] < 1280
                or info["height"] < 720
            ):
                continue
            target = folder / f"photo{len(photos)}.jpg"
            try:
                time.sleep(0.4)
                url = info.get("thumburl", info["url"])
                with Image.open(download(url, "upload.wikimedia.org", 28)) as im:
                    if im.width * im.height > 48000000:
                        continue
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((3840, 3000))
                    im.save(target, quality=95)
            except (requests.RequestException, OSError, ValueError, Image.DecompressionBombError):
                continue
            seen.add(info["url"])
            sources.append(
                {
                    "chapter": ch["title"],
                    "url": info["descriptionurl"],
                    "license": license_name,
                    "query": query,
                }
            )
            photos.append(target)
            if len(photos) == count:
                return photos
            added += 1
            if added >= max(3, math.ceil(count / 7)):
                break
    return photos


def pixabay(ch, folder, count, seen, sources):
    key = os.getenv("PIXABAY_API_KEY")
    videos = []
    if not key:
        return videos
    for query in ch["pixabay"][:3]:
        try:
            data = api(
                "https://pixabay.com/api/videos/",
                params={
                    "key": key,
                    "q": query[:95],
                    "safesearch": "true",
                    "min_width": 1280,
                    "video_type": "film",
                    "per_page": 15,
                },
            )
        except RuntimeError:
            print("Pixabay unavailable. Continuing with Commons.")
            break
        for hit in data.get("hits", []):
            if hit["duration"] < 7 or hit["pageURL"] in seen:
                continue
            sizes = [
                v
                for v in hit["videos"].values()
                if v["width"] >= 1280 and 720 <= v["height"] < v["width"]
            ]
            if not sizes:
                continue
            v = min(sizes, key=lambda item: abs(item["width"] - 1920))
            path = folder / f"stock{len(videos)}.mp4"
            try:
                path.write_bytes(download(v["url"], "pixabay.com", 90).getbuffer())
                stream = next(s for s in probe(path) if s["codec_type"] == "video")
                if float(stream.get("duration", 0)) < 7:
                    continue
            except (
                requests.RequestException,
                ValueError,
                OSError,
                StopIteration,
                subprocess.CalledProcessError,
            ):
                continue
            seen.add(hit["pageURL"])
            sources.append(
                {
                    "chapter": ch["title"],
                    "url": hit["pageURL"],
                    "license": "Pixabay Content License",
                    "query": query,
                }
            )
            videos.append(path)
            if len(videos) >= count:
                return videos
            break
    return videos


GRADE = "eq=contrast=1.04:saturation=0.90,colorbalance=rm=0.035:bm=-0.035"


def shot(src, target, frames, index, last=False):
    if index < 0:
        vf = f"loop=loop=-1:size=1:start=0,setpts=N/({FPS}*TB),fade=in:d=1"
    elif src.suffix == ".mp4":
        vf = (
            "fps=30,scale=1920:1080:force_original_aspect_ratio=increase,"
            "crop=1920:1080,tpad=stop_mode=clone:stop_duration=1," + GRADE
        )
    else:
        # Oversample before zoompan to reduce integer-coordinate jitter.
        progress = f"(0.5-0.5*cos(PI*on/{frames - 1}))"
        if index % 2:
            progress = f"(1-{progress})"
        pan = progress if index % 4 < 2 else f"(1-{progress})"
        vf = (
            "scale=3840:2160:force_original_aspect_ratio=increase,crop=3840:2160,"
            f"zoompan=z='1.025+0.105*{progress}':x='(iw-iw/zoom)*{pan}':"
            f"y='(ih-ih/zoom)*0.42':d={frames}:s=1920x1080:fps=30," + GRADE
        )
    if last:
        vf += f",fade=out:s={frames - FPS - 1}:n={FPS}"
    opts = ["-framerate", "30"] if index < 0 else []
    ff(
        *opts,
        "-i",
        src,
        "-an",
        "-vf",
        vf + ",setsar=1,format=yuv420p",
        "-frames:v",
        str(frames),
        "-r",
        "30",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "16",
        "-threads",
        "4",
        "-video_track_timescale",
        "90000",
        target,
    )


def timeline(durations, seconds):
    # Apportion whole seven-second shots by largest remainder. Map cards
    # absorb the remaining frames, keeping the total exact at any chapter count.
    n = len(durations)
    total = (seconds - 4 * n) // 7
    shares = [total * d / sum(durations) for d in durations]
    counts = [max(1, int(s)) for s in shares]
    while sum(counts) != total:
        if sum(counts) < total:
            counts[max(range(n), key=lambda i: shares[i] - counts[i])] += 1
        else:
            counts[max(range(n), key=lambda i: counts[i] - shares[i])] -= 1
    card_frames, extra = divmod((seconds - total * 7) * FPS, n)
    return [(card_frames + (i < extra), k) for i, k in enumerate(counts)]


def audio_track(folder, duration, seconds):
    tempo = duration / (seconds - 0.35)
    if not 0.70 <= tempo <= 1.35:
        raise ValueError(f"Script needs excessive tempo change ({tempo:.2f}x)")
    ff(
        "-i",
        folder / "speech.wav",
        "-af",
        f"atempo={tempo},apad,atrim=end_sample={seconds * RATE}",
        folder / "timed.wav",
    )
    return tempo


def finish(work, clips, soundtrack, seconds, music):
    listing = work / "clips.txt"
    listing.write_text("".join(f"file '{p.relative_to(work)}'\n" for p in clips))
    mix = "[1:a]aresample=48000,pan=stereo|c0=c0|c1=c0[vo]"
    options = []
    if music.exists():
        options = ["-stream_loop", "-1", "-i", music]
        mix += (
            ";[2:a]aresample=48000,volume=0.12[bg];"
            "[vo][bg]amix=inputs=2:duration=first:normalize=0,"
            f"alimiter=limit=0.96:latency=1,afade=out:st={seconds - 2}:d=2[a]"
        )
    else:
        mix += ";[vo]anull[a]"
    style = (
        "FontName=DejaVu Sans,FontSize=15,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H88000000,BackColour=&H70000000,"
        "Outline=0.7,Shadow=1,Alignment=2,MarginV=19"
    )
    movie = work / "documentary.mp4"
    ff(
        "-f",
        "concat",
        "-safe",
        "1",
        "-i",
        listing,
        "-i",
        soundtrack,
        *options,
        "-filter_complex",
        mix,
        "-map",
        "0:v",
        "-map",
        "[a]",
        "-vf",
        f"subtitles={OUT}/documentary.srt:force_style='{style}'",
        "-t",
        str(seconds),
        "-r",
        "30",
        "-c:v",
        "libx264",
        "-crf",
        "19",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        movie,
    )
    video, sound = probe(movie)
    if (
        video["codec_name"],
        video["width"],
        video["height"],
        video["pix_fmt"],
        video["avg_frame_rate"],
        int(video["nb_frames"]),
        sound["codec_name"],
    ) != ("h264", 1920, 1080, "yuv420p", "30/1", seconds * FPS, "aac") or abs(
        float(sound["duration"]) - seconds
    ) > 0.05:
        raise RuntimeError("Output failed video or audio validation")
    movie.replace(OUT / movie.name)


def fixture(folder):
    ff(
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=220:sample_rate=24000:duration=6.65",
        "-af",
        "volume=0.25",
        folder / "speech.wav",
    )
    ff("-f", "lavfi", "-i", "testsrc2=s=1920x1080", "-frames:v", "1", folder / "test.jpg")
    return 6.65, [
        (i * 0.7, i * 0.7 + 0.6, word)
        for i, word in enumerate(
            [
                "Offline",
                "caption",
                "and",
                "motion",
                "test",
                "for",
                "the",
                "historical",
                "documentary",
            ]
        )
    ]


def build(args, work):
    n = args.chapters
    if args.dry_run:
        chapters = [
            {
                "title": "The Siege of Srirangapatna",
                "region": "Southern India",
                "countries": ["IND"],
                "narration": "Offline test",
            }
        ]
        seconds = 11
    else:
        seconds = SECONDS
        target = round((seconds - 4 * n) * 2.35 / n)
        feedback = ""
        for attempt in range(3):
            try:
                chapters = script(args.topic, n, target, feedback)
            except (ValueError, KeyError):
                if attempt == 2:
                    raise
                continue
            sizes = [len(c["narration"].split()) for c in chapters]
            if min(sizes) >= 0.67 * target and 0.88 <= sum(sizes) / (target * n) <= 1.12:
                break
            feedback = (
                f"Your previous chapter lengths were {sizes} words. "
                f"Rewrite to reach {target} words in every chapter."
            )
            print("Retrying script for narration length", sizes)
        else:
            raise ValueError("Gemini missed the requested word count three times")
    (OUT / "script.json").write_text(json.dumps(chapters, indent=2))
    tracks = []
    for i, ch in enumerate(chapters, 1):
        folder = work / str(i)
        folder.mkdir()
        print("Narrating chapter", i)
        tracks.append(
            fixture(folder) if args.dry_run else asyncio.run(speak(ch, args.voice, folder))
        )
        card(ch, i, folder / "map.png")
    plan = timeline([t[0] for t in tracks], seconds)
    seen, clips, words, sources = set(), [], [], []
    cursor = 0
    soundtrack = work / "soundtrack.wav"
    with wave.open(str(soundtrack), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        for i, ((duration, marks), (frames, k), ch) in enumerate(zip(tracks, plan, chapters), 1):
            folder = work / str(i)
            print(f"Chapter {i}: {frames} map frames, {k} shots")
            tempo = audio_track(folder, duration, k * 7)
            wav.writeframes(bytes(2 * frames * RATE // FPS))
            with wave.open(str(folder / "timed.wav")) as audio:
                wav.writeframes(audio.readframes(audio.getnframes()))
            cursor += frames
            words.extend(
                (cursor / FPS + a / tempo, cursor / FPS + b / tempo, label) for a, b, label in marks
            )
            cursor += k * 7 * FPS
            clips.append(folder / "card.mp4")
            shot(folder / "map.png", clips[-1], frames, -1)
            if args.dry_run:
                photos, stock = [folder / "test.jpg"], []
            else:
                stock = pixabay(ch, folder, k // 4, seen, sources) if k >= 4 else []
                photos = commons(ch, folder, k - len(stock), seen, sources)
            if not photos and not stock and i > 1:
                print(
                    "No new matches. Retrying chapter queries with previously used images allowed."
                )
                photos = commons(ch, folder, k - len(stock), set(), sources)
            if not photos:
                print(f"Chapter {i}: no archival images; using animated map and title-card visuals", flush=True)
                photos = [folder / "map.png"]
            print(f"Using {len(photos)} archival/fallback images and {len(stock)} stock clips")
            slots = {int((j + 1) * k / (len(stock) + 1)): p for j, p in enumerate(stock)}
            num = 0
            for j in range(k):
                src = slots.get(j)
                if src is None:
                    src = photos[num % len(photos)]
                    num += 1
                clips.append(folder / f"shot{j}.mp4")
                shot(src, clips[-1], 7 * FPS, j, last=j == k - 1)
    (OUT / "sources.json").write_text(json.dumps(sources, indent=2))
    subtitles(words, True)
    subtitles(words, False)
    print("Encoding and verifying", seconds, "seconds")
    finish(work, clips, soundtrack, seconds, Path("assets/music.mp3"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", default="")
    parser.add_argument("--chapters", type=int, choices=range(1, 13), default=5)
    parser.add_argument("--voice", default="en-US-AndrewNeural")
    parser.add_argument(
        "--dry-run", action="store_true", help="11s offline fixture in output/preview"
    )
    args = parser.parse_args()
    global OUT
    if args.dry_run:
        OUT = OUT / "preview"
    elif not args.topic.strip() or not os.getenv("GEMINI_API_KEY"):
        parser.error("--topic and GEMINI_API_KEY are required")
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        build(args, Path(temp))
    print("Verified", OUT / "documentary.mp4")


if __name__ == "__main__":
    main()
