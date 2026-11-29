"""Prints the GitHub matrix for a video render: one entry per (shot, chunk).

python3 blender/plan.py <project> <mode: preview|full> [shots e.g. 1,4,12] [frames_per_job]
preview = the middle frame of each shot (one job per shot), full = every frame.
Shot lengths match blender/shots/lightning.py: timing.json if present, else 3.9 words/s.
"""
import json
import math
import os
import sys

FPS = 24
project, mode = sys.argv[1], sys.argv[2]
only = {int(s) for s in sys.argv[3].split(",")} if len(sys.argv) > 3 and sys.argv[3].strip() else None
per_job = int(sys.argv[4]) if len(sys.argv) > 4 else 18
root = os.path.join("projects", project)
story = json.load(open(os.path.join(root, "story.json"), encoding="utf-8"))
tf = os.path.join(root, "build", "timing.json")
timing = json.load(open(tf, encoding="utf-8")) if os.path.exists(tf) else None

entries = []
for i, sc in enumerate(story["scenes"], 1):
    if only and i not in only:
        continue
    if timing:
        t = timing["scenes"][i - 1]
        dur = t["end"] - t["start"]
    else:
        dur = len(sc["narration"].split()) / story.get("wps", 3.9) + 0.35
    n = max(24, round(dur * FPS))
    if mode == "preview":
        entries.append({"shot": i, "chunk": 0, "chunks": 1, "still": str(max(1, int(n * 0.6)))})
    else:
        k = max(1, math.ceil(n / per_job))
        entries += [{"shot": i, "chunk": c, "chunks": k, "still": ""} for c in range(k)]
print(json.dumps({"include": entries}))
