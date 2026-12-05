"""
Shorts pipeline: script -> ElevenLabs voice -> your clips -> captioned vertical MP4.

  python pipeline.py new <name>          make a project from the template
  python pipeline.py prompts <name>      write prompts.md (paste into an image/video AI)
  python pipeline.py generate <name> images   fal.ai FLUX Schnell image per scene (~$0.004 each)
  python pipeline.py generate <name> videos   PixVerse 4 s 540p clip for scenes with "animate": true (~$0.14 each)
        add --force to redo, --only 2,5 for specific scenes
  python pipeline.py voice <name>        ElevenLabs narration + word timings
  python pipeline.py voice <name> --placeholder   silent test voice (no API cost)
  python pipeline.py status <name>       which scene clips are still missing
  python pipeline.py build <name>        assemble final.mp4

Needs: ffmpeg on PATH, and env var ELEVENLABS_API_KEY for the real voice.
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECTS = ROOT / "projects"
W, H, FPS = 1080, 1920, 30
VIDEO_EXT = (".mp4", ".mov", ".webm", ".mkv")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
DEFAULT_VOICE = "JBFqnCBsd6RMkjVDRZzb"  # ElevenLabs premade "George"; change in story.json

TEMPLATE = {
    "title": "What Happens If You Swallow Gum?",
    "voice_id": DEFAULT_VOICE,
    "model_id": "eleven_multilingual_v2",
    "style": "stylized 3D animation, realistic CGI render, soft cinematic lighting, "
             "shallow depth of field, highly detailed, vertical 9:16 frame",
    "music": "",
    "music_volume": 0.12,
    "scenes": [
        {"narration": "This is what happens if you swallow gum.",
         "visual": "close-up of a young man about to swallow a pink piece of chewing gum, worried face",
         "motion": "slow push-in on his face as he gulps"},
        {"narration": "The gum slides down your esophagus and lands in your stomach.",
         "visual": "cutaway x-ray view of a human throat, a pink gum ball sliding down the esophagus",
         "motion": "camera follows the gum downward"},
        {"narration": "Your stomach acid gets to work, but it can't break down the gum base.",
         "visual": "inside a glowing stomach, green acid bubbling around an intact pink gum ball",
         "motion": "bubbles rise, gum stays whole, slow orbit"},
        {"narration": "So it simply keeps moving through your intestines.",
         "visual": "the pink gum ball travelling through winding intestines, cutaway anatomy view",
         "motion": "tracking shot along the intestines"},
        {"narration": "And a few days later, it leaves your body completely.",
         "visual": "the same young man smiling with relief, giving a thumbs up",
         "motion": "slow pull-back"},
        {"narration": "So no, it doesn't stay in you for seven years.",
         "visual": "a calendar with seven years crossed out with a big red X",
         "motion": "red X stamps onto the calendar", "sfx": ""},
    ],
}


# ---------------------------------------------------------------- helpers
def die(msg):
    print("ERROR:", msg)
    sys.exit(1)


def project_dir(name):
    d = PROJECTS / name
    if not (d / "story.json").exists():
        die(f"no project '{name}'. Run: python pipeline.py new {name}")
    return d


def load_story(d):
    return json.loads((d / "story.json").read_text(encoding="utf-8-sig"))


def ffmpeg(*args, cwd=None):
    if not shutil.which("ffmpeg"):
        die("ffmpeg not found on PATH. Install it: winget install Gyan.FFmpeg  (then reopen the terminal)")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)]
    r = subprocess.run(cmd, cwd=cwd)
    if r.returncode != 0:
        die("ffmpeg failed:\n  " + " ".join(cmd))


def probe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def find_clip(d, i):
    for ext in VIDEO_EXT + IMAGE_EXT:
        p = d / "clips" / f"scene{i:02d}{ext}"
        if p.exists():
            return p
    return None


# ---------------------------------------------------------------- commands
def cmd_new(name):
    d = PROJECTS / name
    if d.exists():
        die(f"{d} already exists")
    (d / "clips").mkdir(parents=True)
    (d / "story.json").write_text(json.dumps(TEMPLATE, indent=2), encoding="utf-8")
    print(f"Created {d}\nEdit story.json, then: python pipeline.py prompts {name}")


def cmd_prompts(name):
    d = project_dir(name)
    s = load_story(d)
    lines = [f"# {s['title']} - prompts", "",
             "Generate one image (or 5-10 s video) per scene, save as clips/sceneNN.png or .mp4.", ""]
    for i, sc in enumerate(s["scenes"], 1):
        lines += [f"## Scene {i:02d}  ->  clips/scene{i:02d}.mp4 (or .png)",
                  f"Narration: {sc['narration']}", "",
                  "Image prompt:", "```", f"{sc['visual']}, {s['style']}", "```",
                  "Video/motion prompt:", "```", f"{sc['visual']}. {sc.get('motion', '')}. {s['style']}", "```", ""]
    (d / "prompts.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {d / 'prompts.md'}")


# ---------------------------------------------------------------- fal.ai generation
FAL_IMAGE_MODEL = "fal-ai/flux/schnell"                  # $0.003/megapixel -> ~$0.004 per image
FAL_VIDEO_MODEL = "fal-ai/pixverse/v6/image-to-video"    # 540p no audio: $0.035/s -> ~$0.14 per 4 s clip
# Better but pricier: "fal-ai/flux/dev" (~$0.03/image), "fal-ai/kling-video/v2.5-turbo/pro/image-to-video" (~$0.35/clip)


def fal_run(model, payload, key, label):
    import time
    hdr = {"Authorization": f"Key {key}", "Content-Type": "application/json"}

    def call(url, data=None, method="GET"):
        req = urllib.request.Request(url, data=data, method=method, headers=hdr)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            die(f"fal.ai {e.code} on {label}: {e.read().decode(errors='replace')[:500]}")

    sub = call(f"https://queue.fal.run/{model}", json.dumps(payload).encode(), "POST")
    t0 = time.time()
    while True:
        st = call(sub["status_url"])
        if st.get("status") == "COMPLETED":
            if st.get("error"):
                die(f"fal.ai failed on {label}: {st['error']}")
            break
        print(f"    {label}: {st.get('status', '?').lower()} ({int(time.time() - t0)}s)", end="\r")
        time.sleep(5)
    print()
    return call(sub["response_url"])


def download(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": "shorts-pipeline"})
    with urllib.request.urlopen(req, timeout=300) as r:
        path.write_bytes(r.read())


def cmd_generate(name, what, force=False, only=None):
    key = os.environ.get("FAL_KEY")
    if not key:
        die("set FAL_KEY first (see README)")
    d = project_dir(name)
    s = load_story(d)
    clips = d / "clips"
    for i, sc in enumerate(s["scenes"], 1):
        if only and i not in only:
            continue
        png, mp4 = clips / f"scene{i:02d}.png", clips / f"scene{i:02d}.mp4"
        if what == "images":
            if png.exists() and not force:
                print(f"  scene{i:02d}: image exists, skipping"); continue
            out = fal_run(s.get("image_model", FAL_IMAGE_MODEL), {
                "prompt": f"{sc['visual']}, {s['style']}",
                "image_size": {"width": 864, "height": 1536},
                "seed": s.get("seed", 1234) + i,
                "output_format": "png"}, key, f"scene{i:02d} image")
            download(out["images"][0]["url"], png)
            print(f"  scene{i:02d}: saved {png.name}")
        else:
            if not sc.get("animate", True) and not only:
                print(f"  scene{i:02d}: still image (animate=false), skipping"); continue
            if mp4.exists() and not force:
                print(f"  scene{i:02d}: video exists, skipping"); continue
            if not png.exists():
                print(f"  scene{i:02d}: no image yet, skipping"); continue
            data_uri = "data:image/png;base64," + base64.b64encode(png.read_bytes()).decode()
            model = s.get("video_model", FAL_VIDEO_MODEL)
            payload = {"prompt": f"{sc.get('motion', '')}. {s['style']}",
                       "image_url": data_uri,
                       "negative_prompt": "blur, distort, morphing, extra limbs, low quality, text, watermark"}
            if "pixverse" in model:
                payload.update({"duration": int(s.get("clip_seconds", 4)),
                                "resolution": s.get("video_resolution", "540p"),
                                "style": "3d_animation", "generate_audio_switch": False})
            else:
                payload["duration"] = str(s.get("clip_seconds", 5))
            out = fal_run(model, payload, key, f"scene{i:02d} video")
            download(out["video"]["url"], mp4)
            print(f"  scene{i:02d}: saved {mp4.name}")


def scene_texts(story):
    """Full narration text plus (start,end) char offsets for each scene."""
    parts, spans, pos = [], [], 0
    for sc in story["scenes"]:
        t = sc["narration"].strip()
        spans.append((pos, pos + len(t)))
        parts.append(t)
        pos += len(t) + 1
    return " ".join(parts), spans


def words_from_alignment(text, starts, ends):
    words = []
    for m in re.finditer(r"\S+", text):
        a, b = m.start(), m.end() - 1
        words.append({"word": m.group(), "start": starts[a], "end": ends[b], "char": a})
    return words


def align_voice(text, audio):
    """Word timings for a narration someone recorded (ElevenLabs, own voice...): transcribe it with
    faster-whisper, match its words to the script words, interpolate the gaps. Returns per-character times."""
    import difflib
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        die("pip install faster-whisper")
    model = WhisperModel("small.en", device="cpu", compute_type="int8")
    segs, _ = model.transcribe(str(audio), word_timestamps=True, language="en")
    heard = [(w.word, w.start, w.end) for sg in segs for w in sg.words]
    norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())  # noqa: E731
    script = [(m.start(), m.end(), norm(m.group())) for m in re.finditer(r"\S+", text)]
    sm = difflib.SequenceMatcher(a=[x[2] for x in script], b=[norm(h[0]) for h in heard], autojunk=False)
    t0 = [None] * len(script)
    t1 = [None] * len(script)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            t0[blk.a + k], t1[blk.a + k] = heard[blk.b + k][1], heard[blk.b + k][2]
    print(f"  aligned {sum(x is not None for x in t0)}/{len(script)} script words to the recording")
    known = [i for i, v in enumerate(t0) if v is not None]
    if not known:
        die("could not match the recording to the script text")
    for i in range(len(script)):  # fill unmatched words by interpolating between matched neighbours
        if t0[i] is None:
            lo = max([k for k in known if k < i], default=None)
            hi = min([k for k in known if k > i], default=None)
            if lo is None:
                t0[i] = t1[i] = t0[hi]
            elif hi is None:
                t0[i] = t1[i] = t1[lo]
            else:
                f = (i - lo) / (hi - lo)
                t0[i] = t1[i] = t1[lo] + (t0[hi] - t1[lo]) * f
    starts, ends = [0.0] * len(text), [0.0] * len(text)
    for (a, b, _), x, y in zip(script, t0, t1):
        for c in range(a, b):
            starts[c], ends[c] = x, y
    for c in range(1, len(text)):  # spaces take the time of the previous word end
        if text[c] == " ":
            starts[c], ends[c] = ends[c - 1], ends[c - 1]
    return starts, ends


def edge_voice(text, voice, rate, audio):
    """Free Microsoft Edge neural voice (pip install edge-tts). Returns per-character start/end times."""
    import asyncio
    try:
        import edge_tts
    except ImportError:
        die("pip install edge-tts")

    bounds, chunks = [], []

    async def go():
        try:
            com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
        except TypeError:  # older edge-tts
            com = edge_tts.Communicate(text, voice, rate=rate)
        async for ch in com.stream():
            if ch["type"] == "audio":
                chunks.append(ch["data"])
            elif ch["type"] == "WordBoundary":
                bounds.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    asyncio.run(go())
    audio.write_bytes(b"".join(chunks))
    total = probe_duration(audio) or (bounds[-1][1] + 0.3 if bounds else 1.0)

    def norm(w):
        return re.sub(r"[^a-z0-9]", "", w.lower())

    tokens = list(re.finditer(r"\S+", text))
    tstart, tend = [None] * len(tokens), [None] * len(tokens)
    ti, acc = 0, ""
    for b0, b1, w in bounds:
        w = norm(w)
        while ti < len(tokens) and not norm(tokens[ti].group()):
            ti += 1
        if not w or ti >= len(tokens):
            continue
        if not acc:
            tstart[ti] = b0
        acc += w
        tend[ti] = b1
        if len(acc) >= len(norm(tokens[ti].group())):
            ti += 1
            acc = ""
    last = 0.0  # fill gaps (tokens the voice did not report)
    for i in range(len(tokens)):
        if tstart[i] is None:
            tstart[i] = last
        if tend[i] is None:
            tend[i] = tstart[i] + 0.2
        last = tend[i]
    starts, ends = [0.0] * len(text), [0.0] * len(text)
    for tok, a, b in zip(tokens, tstart, tend):
        for k in range(tok.start(), tok.end()):
            starts[k], ends[k] = a, b
    for k in range(1, len(text)):  # spaces take the previous word's time
        if text[k] == " ":
            starts[k], ends[k] = ends[k - 1], ends[k - 1]
    print(f"Edge voice {voice}: {len(bounds)} word timings for {len(tokens)} words")
    return starts, ends, total


def cmd_voice(name, placeholder=False):
    d = project_dir(name)
    s = load_story(d)
    text, spans = scene_texts(s)
    build = d / "build"
    build.mkdir(exist_ok=True)
    audio = build / "voice.mp3"

    if placeholder:
        # ~2.7 words/sec, evenly spread per word length -> silent track
        t, starts, ends = 0.0, [0.0] * len(text), [0.0] * len(text)
        for m in re.finditer(r"\S+", text):
            dur = 0.12 + 0.055 * len(m.group())
            for k in range(m.start(), m.end()):
                starts[k], ends[k] = t, t + dur
            t += dur + 0.06
        total = t + 0.3
        ffmpeg("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{total:.2f}", "-q:a", "9", audio)
    elif s.get("voice_engine") == "import":
        src = next((d / f for f in ("voice.mp3", "voice.wav", "voice.m4a", "voice.mp4") if (d / f).exists()), None)
        if not src:
            die(f"put your narration file at {d / 'voice.mp3'}")
        ffmpeg("-i", src, "-vn", "-ac", "1", "-ar", "44100", "-b:a", "192k", audio)
        starts, ends = align_voice(text, audio)
        total = probe_duration(audio) or ends[-1] + 0.3
    elif s.get("voice_engine", "edge") == "edge" or not os.environ.get("ELEVENLABS_API_KEY"):
        starts, ends, total = edge_voice(text, s.get("edge_voice", "en-US-ChristopherNeural"),
                                         s.get("edge_rate", "+6%"), audio)
    else:
        key = os.environ.get("ELEVENLABS_API_KEY")
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{s.get('voice_id', DEFAULT_VOICE)}/with-timestamps"
        body = json.dumps({"text": text, "model_id": s.get("model_id", "eleven_multilingual_v2"),
                           "voice_settings": {"stability": 0.45, "similarity_boost": 0.8}}).encode()
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"xi-api-key": key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            die(f"ElevenLabs {e.code}: {e.read().decode(errors='replace')[:400]}")
        audio.write_bytes(base64.b64decode(data["audio_base64"]))
        al = data["alignment"]
        starts, ends = al["character_start_times_seconds"], al["character_end_times_seconds"]
        if len(al["characters"]) != len(text):  # rare; stretch to fit
            n = len(al["characters"])
            starts = [starts[min(n - 1, int(i * n / len(text)))] for i in range(len(text))]
            ends = [ends[min(n - 1, int(i * n / len(text)))] for i in range(len(text))]
        total = probe_duration(audio) or ends[-1] + 0.3

    words = words_from_alignment(text, starts, ends)
    scene_times = []
    for i, (a, _) in enumerate(spans):
        start = 0.0 if i == 0 else starts[a]
        end = starts[spans[i + 1][0]] if i + 1 < len(spans) else total + 0.4
        scene_times.append({"start": round(start, 3), "end": round(end, 3)})
    (build / "timing.json").write_text(json.dumps(
        {"total": total, "words": words, "scenes": scene_times}, indent=1), encoding="utf-8")
    print(f"Voice: {audio} ({total:.1f}s)")
    for i, st in enumerate(scene_times, 1):
        print(f"  scene{i:02d}: {st['end'] - st['start']:.1f}s")


def cmd_status(name):
    d = project_dir(name)
    s = load_story(d)
    for i, _ in enumerate(s["scenes"], 1):
        c = find_clip(d, i)
        print(f"  scene{i:02d}: {c.name if c else 'MISSING (placeholder will be used)'}")
    print("  voice:", "ok" if (d / "build" / "timing.json").exists() else "not generated")


def ass_time(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def write_captions(words, path, per_chunk=3):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Arial Black,{92 if H > W else 64},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,{7 if H > W else 5},3,2,60,60,{560 if H > W else 70},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    out = []
    chunks, cur = [], []
    for w in words:  # break chunks on punctuation too
        cur.append(w)
        if len(cur) >= per_chunk or re.search(r"[.,!?;:]$", w["word"]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    for ci, ch in enumerate(chunks):
        chunk_end = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else ch[-1]["end"] + 0.4
        for wi, w in enumerate(ch):
            st = w["start"]
            en = ch[wi + 1]["start"] if wi + 1 < len(ch) else chunk_end
            txt = []
            for k, x in enumerate(ch):
                clean = re.sub(r"[{}\\]", "", x["word"]).upper()
                txt.append("{\\c&H00F0FF&}" + clean + "{\\c&HFFFFFF&}" if k == wi else clean)
            pop = "{\\fscx112\\fscy112\\t(0,90,\\fscx100\\fscy100)}"
            out.append(f"Dialogue: 0,{ass_time(st)},{ass_time(en)},Cap,,0,0,0,,{pop}{' '.join(txt)}")
    path.write_text(head + "\n".join(out) + "\n", encoding="utf-8")


def set_aspect(s):
    global W, H
    W, H = (1920, 1080) if s.get("aspect") == "16:9" else (1080, 1920)


def cmd_build(name):
    d = project_dir(name)
    s = load_story(d)
    set_aspect(s)
    build = d / "build"
    tf = build / "timing.json"
    if not tf.exists():
        die(f"no voice yet. Run: python pipeline.py voice {name}")
    timing = json.loads(tf.read_text(encoding="utf-8"))
    if len(timing["scenes"]) != len(s["scenes"]):
        die("story.json changed since the voice was made - run voice again")

    seg_dir = build / "segments"
    seg_dir.mkdir(exist_ok=True)
    fit = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS}")
    concat = []
    for i, st in enumerate(timing["scenes"], 1):
        dur = st["end"] - st["start"]
        seg = seg_dir / f"seg{i:02d}.mp4"
        clip = find_clip(d, i)
        enc = ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", seg]
        if clip is None:
            print(f"  scene{i:02d}: placeholder ({dur:.1f}s)")
            hue = (i * 47) % 360
            ffmpeg("-f", "lavfi", "-i", f"color=c=0x203040:s={W}x{H}:r={FPS}", "-t", f"{dur:.3f}",
                   "-vf", f"hue=h={hue}:s=2", *enc)
        elif clip.suffix.lower() in IMAGE_EXT:
            print(f"  scene{i:02d}: image + slow zoom ({dur:.1f}s)")
            frames = max(1, int(dur * FPS))
            zoom = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
                    f"zoompan=z='1+0.12*on/{frames}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                    f":s={W}x{H}:fps={FPS},setsar=1")
            ffmpeg("-loop", "1", "-framerate", FPS, "-i", clip, "-frames:v", frames, "-vf", zoom, *enc)
        else:
            src = probe_duration(clip) or dur
            if src >= dur * 0.8:  # slow down a bit if slightly short, else loop
                speed = max(1.0, dur / src)
                print(f"  scene{i:02d}: video ({src:.1f}s -> {dur:.1f}s)")
                ffmpeg("-i", clip, "-t", f"{dur:.3f}", "-vf", f"setpts={speed:.4f}*PTS,{fit}", *enc)
            else:
                print(f"  scene{i:02d}: video looped ({src:.1f}s -> {dur:.1f}s)")
                ffmpeg("-stream_loop", "-1", "-i", clip, "-t", f"{dur:.3f}", "-vf", fit, *enc)
        concat.append(f"file '{seg.name}'")
    (seg_dir / "list.txt").write_text("\n".join(concat), encoding="utf-8")
    ffmpeg("-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "../video_only.mp4", cwd=seg_dir)

    write_captions(timing["words"], build / "captions.ass")

    # audio: voice + optional music + optional per-scene sfx
    inputs = ["-i", "video_only.mp4", "-i", "voice.mp3"]
    filt, mix, n = [], ["[1:a]"], 2
    music = s.get("music")
    if music:
        mp = (ROOT / music) if not Path(music).is_absolute() else Path(music)
        if mp.exists():
            inputs += ["-stream_loop", "-1", "-i", str(mp)]
            filt.append(f"[{n}:a]volume={s.get('music_volume', 0.12)}[m]")
            mix.append("[m]")
            n += 1
        else:
            print(f"  (music file not found: {mp})")
    # ambience beds: {"file", "from": scene, "to": scene, "vol"} looped over those scenes
    for amb in s.get("ambience", []):
        fp = ROOT / amb["file"]
        if not fp.exists():
            print(f"  (ambience not found: {fp})")
            continue
        a0 = timing["scenes"][amb["from"] - 1]["start"]
        a1 = timing["scenes"][amb["to"] - 1]["end"]
        ln, ms = a1 - a0, int(a0 * 1000)
        inputs += ["-stream_loop", "-1", "-i", str(fp)]
        filt.append(f"[{n}:a]atrim=0:{ln:.3f},afade=t=in:d=0.3,afade=t=out:st={max(0, ln - 0.4):.3f}:d=0.4,"
                    f"adelay={ms}|{ms},volume={amb.get('vol', 0.2)}[s{n}]")
        mix.append(f"[s{n}]")
        n += 1
    # sfx per scene: "file" or [{"file", "t": seconds into scene | "frac": 0-1 of scene, "vol"}]
    for i, sc in enumerate(s["scenes"]):
        fxs = sc.get("sfx") or []
        if isinstance(fxs, (str, dict)):
            fxs = [fxs]
        st = timing["scenes"][i]
        for fx in fxs:
            if isinstance(fx, str):
                fx = {"file": fx}
            fp = ROOT / fx["file"]
            if not fp.exists():
                print(f"  (sfx not found: {fp})")
                continue
            off = fx.get("t", fx.get("frac", 0) * (st["end"] - st["start"]))
            ms = max(0, int((st["start"] + off) * 1000))
            inputs += ["-i", str(fp)]
            filt.append(f"[{n}:a]adelay={ms}|{ms},volume={fx.get('vol', 0.6)}[s{n}]")
            mix.append(f"[s{n}]")
            n += 1
    filt.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,alimiter=limit=0.95[a]")
    # info cards: per scene "cards": [{"style": card|timer|stamp, "title", "sub", "t" or "frac", "dur",
    #                                    "pos": [x, y], "point": [x, y]}]  (positions are 0-1 of the frame)
    vlab = "[0:v]"
    card_root = build / "cards"
    if any(sc.get("cards") for sc in s["scenes"]):
        sys.path.insert(0, str(ROOT / "tools"))
        import shutil
        from cards import render as render_card
        shutil.rmtree(card_root, ignore_errors=True)
        k = 0
        for i, sc in enumerate(s["scenes"]):
            st = timing["scenes"][i]
            for spec in sc.get("cards") or []:
                off = spec.get("t", spec.get("frac", 0.15) * (st["end"] - st["start"]))
                at = st["start"] + off
                if spec.get("word"):  # pop in exactly when this word is spoken in the scene
                    key = re.sub(r"[^a-z0-9]", "", spec["word"].lower())
                    hit = next((w for w in timing["words"] if st["start"] - 0.05 <= w["start"] < st["end"]
                                and key in re.sub(r"[^a-z0-9]", "", w["word"].lower())), None)
                    if hit:
                        at = hit["start"] - 0.05
                    else:
                        print(f"  (card word '{spec['word']}' not found in scene {i + 1})")
                if "dur" not in spec:
                    spec = dict(spec, dur=max(1.2, st["end"] - at - 0.1))
                x, y, nfr = render_card(spec, W, H, FPS, str(card_root / f"c{k:03d}"))
                inputs += ["-framerate", str(FPS), "-i", str(card_root / f"c{k:03d}" / "c_%04d.png")]
                filt.append(f"[{n}:v]setpts=PTS-STARTPTS+{at:.3f}/TB[cd{k}]")
                filt.append(f"{vlab}[cd{k}]overlay={x}:{y}:eof_action=pass[vc{k}]")
                vlab = f"[vc{k}]"
                n += 1
                k += 1
        print(f"  {k} info cards")
    filt.append(f"{vlab}subtitles=captions.ass[v]")
    out = d / "final.mp4"
    ffmpeg(*inputs, "-filter_complex", ";".join(filt), "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-t", f"{timing['total'] + 0.4:.2f}",
           "-movflags", "+faststart", "../final.mp4", cwd=build)
    print(f"Done: {out}")


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ("new", "prompts", "voice", "status", "build", "generate"):
        print(__doc__)
        sys.exit(0)
    cmd, name = a[0], a[1]
    if cmd == "generate":
        what = a[2] if len(a) > 2 else ""
        if what not in ("images", "videos"):
            die("use: generate <name> images|videos [--force] [--only 1,3,5]")
        only = None
        if "--only" in a:
            only = {int(x) for x in a[a.index("--only") + 1].split(",")}
        cmd_generate(name, what, force="--force" in a, only=only)
    elif cmd == "new":
        cmd_new(name)
    elif cmd == "prompts":
        cmd_prompts(name)
    elif cmd == "voice":
        cmd_voice(name, placeholder="--placeholder" in a)
    elif cmd == "status":
        cmd_status(name)
    elif cmd == "build":
        cmd_build(name)


if __name__ == "__main__":
    main()
