# Shorts pipeline (3D-style explainer shorts)

Idea → script → ElevenLabs voice → you make the clips → captioned 1080x1920 MP4.

## One-time setup
1. Install ffmpeg: `winget install Gyan.FFmpeg`, then reopen PowerShell.
2. Get an ElevenLabs API key (elevenlabs.io → Profile → API Keys) and save it **yourself**:
   `setx ELEVENLABS_API_KEY "your-key-here"`, then reopen PowerShell.
3. For automatic clips: make a fal.ai account, add a few dollars of credit, create an API key,
   then `setx FAL_KEY "your-fal-key"` and reopen PowerShell.
   `python pipeline.py generate <name> images` then `python pipeline.py generate <name> videos`
   Images ~$0.004 each; only scenes with `"animate": true` become 4 s PixVerse clips (~$0.14 each),
   the rest get a slow zoom. 4 animated scenes ≈ $0.60 per short.
4. (Optional) Put background music in `music/` and sound effects in `sfx/`.

## Making a short
```
python pipeline.py new swallow-gum        # creates projects/swallow-gum/story.json
# edit story.json: title, scenes (narration + visual + motion)
python pipeline.py prompts swallow-gum    # writes prompts.md
# paste each prompt into an AI tool, save results as clips/scene01.mp4 (or .png) ...
python pipeline.py voice swallow-gum      # ElevenLabs voice + word timings
python pipeline.py status swallow-gum     # see which clips are missing
python pipeline.py build swallow-gum      # -> projects/swallow-gum/final.mp4
```
Test without spending ElevenLabs credits: `python pipeline.py voice swallow-gum --placeholder`.
Missing clips become coloured placeholder cards, so you can preview timing any time.

## story.json
- `voice_id` – any voice ID from your ElevenLabs Voice Library.
- `style` – appended to every prompt so all scenes look consistent.
- `music` – e.g. `"music/calm.mp3"`; `music_volume` 0.08–0.15 works well.
- per scene `sfx` – e.g. `"sfx/whoosh.mp3"`, plays at the scene start.

## Free/cheap tools for the clips
- Images: Bing Image Creator, Meta AI, Leonardo (free tier), Ideogram.
- Image → video (5–10 s): Kling, Hailuo/MiniMax, Pika, Luma Dream Machine (daily free credits).
Tip: make the image first, then animate it with the motion prompt — characters stay consistent.

## What makes this format work
- Hook in the first line: "This is what happens if…" with the payoff visual on screen at 0 s.
- 6–10 scenes, 20–40 s total, one idea per scene, cut every 3–5 s.
- Same character/look in every scene (reuse one description in `visual`).
- End on a twist or myth-bust so people rewatch.
