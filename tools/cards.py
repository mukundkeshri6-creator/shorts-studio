"""Animated info cards, drawn in 2D and laid over the finished video (crisp, no re-render needed).

Card styles (set per scene in story.json, see pipeline.py build):
  card   big value + small label in a dark rounded box with a cyan accent bar, optional pointer line to a spot
  timer  small pill with a clock icon in the top-left corner ("WEEK 2", "0.001 SEC")
  stamp  one huge word with a glow, centre screen ("BOOM")

Each card becomes a short transparent PNG sequence (pop in, hold, fade out) cropped to its own box,
so ffmpeg only overlays a small image. Positions are fractions of the frame: [x, y] with 0,0 = top-left.
"""
import math
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(ROOT, "assets", "fonts")
CYAN = (64, 214, 255)
WHITE = (255, 255, 255)
BOX = (12, 16, 24)


def font(size, weight="Bold"):
    for name in (f"Poppins-{weight}.ttf", "Poppins-Bold.ttf"):
        p = os.path.join(FONT_DIR, name)
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def ease_out_back(t):
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def _text_size(draw, text, f):
    box = draw.textbbox((0, 0), text, font=f)
    return box[2] - box[0], box[3] - box[1], box[1]


def draw_card_box(spec, W, H):
    """The finished (fully popped-in) card as an RGBA image, plus its anchor point (card centre)."""
    u = W / 1080 if H > W else H / 1080  # scale everything with the short side
    title = str(spec.get("title", "")).upper()
    sub = str(spec.get("sub", "")).upper()
    color = tuple(spec.get("color", CYAN))
    ft, fs = font(int(64 * u), "ExtraBold"), font(int(26 * u), "SemiBold")
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tw, th, toff = _text_size(tmp, title, ft)
    sw, sh, soff = _text_size(tmp, sub, fs) if sub else (0, 0, 0)
    padx, pady, bar, gap = int(34 * u), int(24 * u), int(9 * u), int(10 * u)
    w = max(tw, sw) + padx * 2 + bar
    h = th + (sh + gap if sub else 0) + pady * 2
    glow = int(18 * u)
    img = Image.new("RGBA", (w + glow * 2, h + glow * 2), (0, 0, 0, 0))
    # soft shadow/glow behind the box
    sh_img = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh_img).rounded_rectangle([glow, glow, glow + w, glow + h], radius=int(22 * u),
                                             fill=(*color, 70))
    img = Image.alpha_composite(img, sh_img.filter(ImageFilter.GaussianBlur(glow * 0.6)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([glow, glow, glow + w, glow + h], radius=int(22 * u), fill=(*BOX, 232),
                        outline=(*color, 150), width=max(1, int(2 * u)))
    d.rounded_rectangle([glow + int(10 * u), glow + pady, glow + int(10 * u) + bar, glow + h - pady],
                        radius=bar // 2, fill=(*color, 255))
    x0 = glow + padx + bar
    d.text((x0, glow + pady - toff), title, font=ft, fill=WHITE)
    if sub:
        d.text((x0, glow + pady + th + gap - soff), sub, font=fs, fill=(*color, 255))
    return img


def draw_timer(spec, W, H):
    u = W / 1080 if H > W else H / 1080
    text = str(spec.get("title", "")).upper()
    color = tuple(spec.get("color", CYAN))
    f = font(int(36 * u), "Bold")
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tw, th, toff = _text_size(tmp, text, f)
    r = int(20 * u)
    padx, pady = int(24 * u), int(16 * u)
    w, h = tw + padx * 3 + r * 2, th + pady * 2
    img = Image.new("RGBA", (w + 8, h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, 4 + w, 4 + h], radius=h // 2, fill=(*BOX, 225), outline=(*color, 200),
                        width=max(1, int(2 * u)))
    cx, cy = 4 + padx + r, 4 + h // 2  # clock icon
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(*color, 255), width=max(2, int(4 * u)))
    d.line([cx, cy, cx, cy - int(r * 0.6)], fill=(*color, 255), width=max(2, int(4 * u)))
    d.line([cx, cy, cx + int(r * 0.5), cy], fill=(*color, 255), width=max(2, int(4 * u)))
    d.text((cx + r + padx, cy - th // 2 - toff), text, font=f, fill=WHITE)
    return img


def draw_stamp(spec, W, H):
    u = W / 1080 if H > W else H / 1080
    text = str(spec.get("title", "")).upper()
    color = tuple(spec.get("color", (255, 214, 64)))
    f = font(int(150 * u), "ExtraBold")
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tw, th, toff = _text_size(tmp, text, f)
    g = int(40 * u)
    img = Image.new("RGBA", (tw + g * 2, th + g * 2), (0, 0, 0, 0))
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).text((g, g - toff), text, font=f, fill=(*color, 230))
    img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(g * 0.45)))
    d = ImageDraw.Draw(img)
    d.text((g, g - toff), text, font=f, fill=WHITE, stroke_width=int(6 * u), stroke_fill=(20, 20, 20))
    return img


def render(spec, W, H, fps, out_dir):
    """Writes out_dir/c_%04d.png and returns (x, y) where the sequence's top-left goes on the frame,
    and the number of frames."""
    os.makedirs(out_dir, exist_ok=True)
    style = spec.get("style", "card")
    base = {"card": draw_card_box, "timer": draw_timer, "stamp": draw_stamp}[style](spec, W, H)
    dur = float(spec.get("dur", 2.6))
    n = max(int(dur * fps), 8)
    n_in, n_out = int(0.28 * fps), int(0.22 * fps)
    u = W / 1080 if H > W else H / 1080
    if style == "timer":
        pos = spec.get("pos", [0.04, 0.05] if H > W else [0.03, 0.05])
        cx, cy = int(pos[0] * W) + base.width // 2, int(pos[1] * H) + base.height // 2
    else:
        pos = spec.get("pos", [0.5, 0.2] if style == "card" else [0.5, 0.42])
        cx, cy = int(pos[0] * W), int(pos[1] * H)
    point = spec.get("point") if style == "card" else None
    # canvas = box that holds the card at max pop size plus the pointer line
    xs = [cx - base.width * 0.6, cx + base.width * 0.6]
    ys = [cy - base.height * 0.6, cy + base.height * 0.6]
    if point:
        px, py = int(point[0] * W), int(point[1] * H)
        xs += [px - 20 * u, px + 20 * u]
        ys += [py - 20 * u, py + 20 * u]
    X0, Y0 = int(max(0, min(xs))), int(max(0, min(ys)))
    X1, Y1 = int(min(W, max(xs))), int(min(H, max(ys)))
    cw, ch = max(2, X1 - X0), max(2, Y1 - Y0)
    cw += cw % 2
    ch += ch % 2
    for i in range(n):
        t_in = clamp(i / max(1, n_in))
        t_out = clamp((n - 1 - i) / max(1, n_out))
        alpha = min(t_in, t_out)
        scale = ease_out_back(t_in) if style != "timer" else 1.0
        if style == "stamp":
            scale = 1.6 - 0.6 * ease_out_back(t_in)
        frame = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        if point:  # pointer: line grows from the card to the target, then a glowing dot
            d = ImageDraw.Draw(frame)
            lt = clamp((i - n_in * 0.5) / max(1, n_in))
            ex, ey = cx + (px - cx) * lt, cy + (py - cy) * lt
            col = (*tuple(spec.get("color", CYAN)), int(255 * alpha))
            d.line([cx - X0, cy - Y0, ex - X0, ey - Y0], fill=col, width=max(2, int(4 * u)))
            if lt >= 1:
                r = int(10 * u)
                d.ellipse([px - X0 - r, py - Y0 - r, px - X0 + r, py - Y0 + r], fill=col)
                d.ellipse([px - X0 - 2 * r, py - Y0 - 2 * r, px - X0 + 2 * r, py - Y0 + 2 * r],
                          outline=(*col[:3], int(120 * alpha)), width=max(1, int(3 * u)))
        if scale > 0.02:
            bw, bh = max(1, int(base.width * scale)), max(1, int(base.height * scale))
            card = base.resize((bw, bh), Image.LANCZOS)
            if alpha < 1:
                a = card.getchannel("A").point(lambda v: int(v * alpha))
                card.putalpha(a)
            frame.alpha_composite(card, (int(cx - X0 - bw / 2), int(cy - Y0 - bh / 2)))
        frame.save(os.path.join(out_dir, f"c_{i:04d}.png"), compress_level=1)
    return X0, Y0, n


if __name__ == "__main__":  # quick look: python tools/cards.py out.png
    import sys
    W, H = 1080, 1920
    bg = Image.new("RGBA", (W, H), (40, 90, 160, 255))
    for spec in ({"title": "30,000 AMPS", "sub": "in one lightning bolt", "pos": [0.5, 0.2], "point": [0.5, 0.45]},
                 {"style": "timer", "title": "0.001 SEC"},
                 {"style": "stamp", "title": "BOOM", "pos": [0.5, 0.65]}):
        X, Y, n = render(spec, W, H, 30, "_cardtest")
        bg.alpha_composite(Image.open(os.path.join("_cardtest", f"c_{n - int(0.22 * 30) - 3:04d}.png")), (X, Y))
    bg.convert("RGB").save(sys.argv[1] if len(sys.argv) > 1 else "cards_test.png")
    print("ok")
