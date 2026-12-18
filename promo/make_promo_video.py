#!/usr/bin/env python3
"""Build the 54-second AI App Rescue motion-graphics promo.

Everything is generated locally with Pillow + numpy and piped straight into
ffmpeg. No stock footage, no AI-generated people or voices: the spoken lines
are the seller's own first-person script, rendered with the local flite TTS
engine, and the visuals use her real service, stack and public-project facts.

Usage:
    python make_promo_video.py --stills 1,4,8 --contact
    python make_promo_video.py --audio-only
    python make_promo_video.py --render
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


# ---------------------------------------------------------------------------
# Paths, timing, palette
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
VIDEO_DIR = BASE_DIR / "video"
AUDIO_DIR = VIDEO_DIR / "audio"
IMAGES_DIR = BASE_DIR / "images"
STILLS_DIR = VIDEO_DIR / "stills"

W, H = 1920, 1080
FPS = 30
SR = 44100

_FFMPEG_CANDIDATES = [
    os.environ.get("FFMPEG", ""),
    shutil.which("ffmpeg") or "",
    r"C:\Users\Sosod\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe",
]
FFMPEG = next((p for p in _FFMPEG_CANDIDATES if p and Path(p).exists()), "ffmpeg")

FONT_DIR = Path("C:/Windows/Fonts")
STYLE_FILES = {
    "bold": "seguibl.ttf",
    "semibold": "seguisb.ttf",
    "regular": "segoeui.ttf",
    "serif": "georgiai.ttf",
    "mono": "consola.ttf",
    "monob": "consolab.ttf",
    "sym": "seguisym.ttf",
}

LIME = (201, 247, 104, 255)
LIME_SOFT = (162, 205, 96, 255)
WHITE = (242, 248, 236, 255)
SOFT = (211, 224, 208, 255)
MUTED = (151, 172, 155, 255)
DIM = (98, 120, 103, 255)
ORANGE = (255, 111, 77, 255)
RED = (255, 98, 73, 255)
GREEN = (132, 226, 150, 255)
DARK = (7, 18, 12, 255)
DARKER = (4, 10, 7, 255)
PANEL = (11, 27, 19, 255)
PANEL_2 = (18, 38, 27, 255)
BORDER = (38, 68, 50, 255)
BORDER_BRIGHT = (63, 105, 75, 255)
INK = (6, 17, 11, 255)

NOISE = Image.new("RGB", (W, H), (3, 8, 6))

VOICE_FILES = [f"vo_0{i}.wav" for i in range(1, 8)]
# TTS-friendly spellings fed to the local flite/slt voice. They are embedded
# so a GitHub Actions checkout can regenerate the voice lines from source
# without committing binary audio.
TTS_SCRIPTS = [
    "Your A.I.-built app almost works. Then the build goes red, a flow breaks, or C.I. won't pass.",
    "Hi, I'm Sara, the developer behind AI App Rescue. I fix A.I.-built and hand-built web apps: bugs, build errors, and failing C.I.",
    "I find the root cause, make the smallest clean fix, and prove it: a pull request or clean patch, before-and-after evidence, and a clear explanation.",
    "I work with TypeScript, JavaScript, Python, GitHub Actions, and deploy config.",
    "My public work includes a live Stellar smart-contract project, an upstream dot NET contribution, and zero-backend agentic web apps.",
    "Fixed scope. Tested fixes. Evidence you can check.",
    "AI App Rescue. Your app almost works. I make it work.",
]
LEADS = [0.55, 0.45, 0.45, 0.45, 0.45, 0.40, 0.50]
TAILS = [0.55, 0.65, 0.65, 0.55, 0.70, 0.85, 2.80]

SECTION_LABELS = [
    "THE PROBLEM",
    "WHO I AM",
    "HOW I WORK",
    "THE TOOLBOX",
    "RECEIPTS",
    "THE PROMISE",
    "LET'S TALK",
]

SCRIPT_CLEAN = [
    "Your AI-built app almost works. Then the build goes red, a flow breaks, or CI won't pass.",
    "Hi, I'm Sara, the developer behind AI App Rescue. I fix AI-built and hand-built web apps: bugs, build errors, and failing CI.",
    "I find the root cause, make the smallest clean fix, and prove it: a pull request or clean patch, before-and-after evidence, and a clear explanation.",
    "I work with TypeScript, JavaScript, Python, GitHub Actions, and deploy config.",
    "My public work includes a live Stellar smart-contract project, an upstream .NET contribution, and zero-backend agentic web apps.",
    "Fixed scope. Tested fixes. Evidence you can check.",
    "AI App Rescue. Your app almost works. I make it work.",
]


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------


def clamp(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return a if x < a else b if x > b else x


def smooth(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x: float) -> float:
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in(x: float) -> float:
    x = clamp(x)
    return x * x


# ---------------------------------------------------------------------------
# Fonts / text tiles
# ---------------------------------------------------------------------------

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
_LINE_CACHE: dict[tuple, Image.Image] = {}
_TILE_CACHE: dict[tuple, Image.Image] = {}
_SCENE_CACHE: dict[str, object] = {}


def font(style: str, size: int) -> ImageFont.FreeTypeFont:
    key = (style, size)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(str(FONT_DIR / STYLE_FILES[style]), size)
    return _FONT_CACHE[key]


def text_width(text: str, style: str, size: int) -> float:
    dummy = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    return float(dummy.textlength(text, font=font(style, size)))


def fit_size(text: str, style: str, max_width: int, start: int = 46, minimum: int = 28) -> int:
    for size in range(start, minimum - 1, -1):
        if text_width(text, style, size) <= max_width:
            return size
    return minimum


def line_tile(parts, tracking: float = 0.0) -> Image.Image:
    """RGBA tile for a line composed of (text, style, size, fill) segments."""
    key = (tuple((t, st, sz, tuple(f)) for t, st, sz, f in parts), round(tracking, 3))
    if key in _LINE_CACHE:
        return _LINE_CACHE[key]

    fonts = [font(st, sz) for _, st, sz, _ in parts]
    dummy = ImageDraw.Draw(Image.new("RGBA", (2, 2)))
    asc = max(f.getmetrics()[0] for f in fonts)
    desc = max(f.getmetrics()[1] for f in fonts)

    widths: list[float] = []
    for (text, _, _, _), f in zip(parts, fonts):
        if tracking:
            w = sum(dummy.textlength(ch, font=f) for ch in text) + tracking * max(0, len(text) - 1)
        else:
            w = dummy.textlength(text, font=f)
        widths.append(float(w))

    pad = 6
    tw = int(math.ceil(sum(widths))) + pad * 2 + 2
    th = int(asc + desc) + pad * 2
    tile = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    x = float(pad)
    for (text, _, _, fill), f, w in zip(parts, fonts, widths):
        if tracking:
            for ch in text:
                d.text((x, pad + asc), ch, font=f, fill=fill, anchor="ls")
                x += dummy.textlength(ch, font=f) + tracking
        else:
            d.text((x, pad + asc), text, font=f, fill=fill, anchor="ls")
            x += w
    _LINE_CACHE[key] = tile
    return tile


def paste_alpha(dst: Image.Image, tile: Image.Image, x: float, y: float, alpha: float = 1.0) -> None:
    if alpha <= 0.003:
        return
    px, py = int(round(x)), int(round(y))
    if alpha >= 0.995:
        dst.paste(tile, (px, py), tile)
    else:
        mask = tile.getchannel("A").point(lambda v: int(v * alpha))
        dst.paste(tile, (px, py), mask)


def put_text(dst, parts, x, y, alpha=1.0, anchor="lt", tracking=0.0):
    tile = line_tile(parts, tracking)
    px, py = x, y
    if anchor[0] == "c":
        px -= tile.width / 2
    elif anchor[0] == "r":
        px -= tile.width
    if anchor[1] == "m":
        py -= tile.height / 2
    elif anchor[1] == "b":
        py -= tile.height
    paste_alpha(dst, tile, px, py, alpha)
    return tile


def enter_text(dst, parts, x, y, s, start, dur=0.5, dist=22, alpha=1.0, anchor="lt", tracking=0.0):
    k = ease_out((s - start) / dur) if dur > 0 else (1.0 if s >= start else 0.0)
    if k <= 0:
        return
    put_text(dst, parts, x, y + (1 - k) * dist, alpha=alpha * min(1.0, k), anchor=anchor, tracking=tracking)


def enter_tile(dst, tile, x, y, s, start, dur=0.5, dist=22, alpha=1.0):
    k = ease_out((s - start) / dur) if dur > 0 else (1.0 if s >= start else 0.0)
    if k <= 0:
        return
    paste_alpha(dst, tile, x, y + (1 - k) * dist, alpha=alpha * min(1.0, k))


# ---------------------------------------------------------------------------
# Shapes / reusable components
# ---------------------------------------------------------------------------


def rounded_tile(w, h, radius, fill, border=None, border_width=2):
    key = ("rr", int(w), int(h), int(radius), tuple(fill), tuple(border) if border else None, border_width)
    if key in _TILE_CACHE:
        return _TILE_CACHE[key]
    tile = Image.new("RGBA", (int(w), int(h)), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    d.rounded_rectangle(
        (0, 0, int(w) - 1, int(h) - 1),
        radius=radius,
        fill=fill,
        outline=border,
        width=border_width if border else 0,
    )
    _TILE_CACHE[key] = tile
    return tile


def panel_tile(w, h, radius=26, fill=PANEL, border=BORDER, shadow=True):
    key = ("panel", int(w), int(h), int(radius), tuple(fill), tuple(border), bool(shadow))
    if key in _TILE_CACHE:
        return _TILE_CACHE[key]
    pad = 44
    tile = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", tile.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle(
            (pad, pad + 14, pad + w, pad + h + 14), radius=radius, fill=(0, 0, 0, 145)
        )
        sh = sh.filter(ImageFilter.GaussianBlur(18))
        tile = Image.alpha_composite(tile, sh)
    d = ImageDraw.Draw(tile)
    d.rounded_rectangle((pad, pad, pad + w, pad + h), radius=radius, fill=fill, outline=border, width=2)
    _TILE_CACHE[key] = tile
    return tile


def enter_panel(dst, x, y, w, h, s, start, dur=0.55, dist=26, alpha=1.0, fill=PANEL, border=BORDER, radius=26):
    tile = panel_tile(w, h, radius=radius, fill=fill, border=border)
    enter_tile(dst, tile, x - 44, y - 44, s, start, dur=dur, dist=dist, alpha=alpha)


def pill_tile(parts, padx=22, pady=10, fill=PANEL_2, border=BORDER, tracking=0.0, radius=None):
    key = (
        "pill",
        tuple((t, st, sz, tuple(f)) for t, st, sz, f in parts),
        padx,
        pady,
        tuple(fill),
        tuple(border) if border else None,
        round(tracking, 2),
        radius,
    )
    if key in _TILE_CACHE:
        return _TILE_CACHE[key]
    txt = line_tile(parts, tracking)
    w = int(txt.width + padx * 2)
    h = int(txt.height + pady * 2)
    tile = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    rr = radius if radius is not None else (h - 1) // 2
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=rr, fill=fill, outline=border, width=2 if border else 0)
    tile.alpha_composite(txt, (max(0, (w - txt.width) // 2), max(0, (h - txt.height) // 2)))
    _TILE_CACHE[key] = tile
    return tile


def pill_center(dst, tile, cx, cy, alpha=1.0):
    paste_alpha(dst, tile, cx - tile.width / 2, cy - tile.height / 2, alpha)


def glow_tile(diameter, color=LIME, max_alpha=60):
    key = ("glow", int(diameter), tuple(color), int(max_alpha))
    if key in _TILE_CACHE:
        return _TILE_CACHE[key]
    d = int(diameter)
    yy, xx = np.mgrid[0:d, 0:d].astype(np.float32)
    rr = np.sqrt(((xx - d / 2) / (d / 2)) ** 2 + ((yy - d / 2) / (d / 2)) ** 2)
    a = (np.clip(1 - rr, 0, 1) ** 1.7 * max_alpha).astype(np.uint8)
    arr = np.zeros((d, d, 4), dtype=np.uint8)
    arr[..., 0] = color[0]
    arr[..., 1] = color[1]
    arr[..., 2] = color[2]
    arr[..., 3] = a
    tile = Image.fromarray(arr, "RGBA")
    _TILE_CACHE[key] = tile
    return tile


def mark_tile(size: int) -> Image.Image:
    key = ("mark", int(size))
    if key in _TILE_CACHE:
        return _TILE_CACHE[key]
    s = 512
    base = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.24), fill=LIME)

    def stroke(points, color, width):
        d.line(points, fill=color, width=width, joint="curve")
        for x, y in points:
            d.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=color)

    stroke([(178, 152), (100, 256), (178, 360)], INK, 40)
    stroke([(334, 152), (412, 256), (334, 360)], INK, 40)
    stroke([(300, 118), (212, 394)], ORANGE, 36)
    out = base.resize((size, size), Image.Resampling.LANCZOS)
    _TILE_CACHE[key] = out
    return out


def avatar_tile(size: int) -> Image.Image:
    key = ("avatar", size)
    if key in _TILE_CACHE:
        return _TILE_CACHE[key]
    img = Image.open(IMAGES_DIR / "profile-avatar.png").convert("RGBA")
    out = img.resize((size, size), Image.Resampling.LANCZOS)
    # The source PNG has a very dark square background. Mask it to a circle so
    # it melts into the scene instead of showing a darker square around it.
    m = size * 4
    mask = Image.new("L", (m, m), 0)
    ImageDraw.Draw(mask).ellipse((2, 2, m - 3, m - 3), fill=255)
    mask = mask.resize((size, size), Image.Resampling.LANCZOS)
    out.putalpha(mask)
    _TILE_CACHE[key] = out
    return out


def ring_tile(diameter: int) -> Image.Image:
    key = ("ring", diameter)
    if key in _TILE_CACHE:
        return _TILE_CACHE[key]
    pad = 16
    s = diameter + pad * 2
    tile = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    bbox = (pad, pad, pad + diameter, pad + diameter)
    d.ellipse(bbox, outline=(124, 164, 90, 90), width=2)
    d.arc(bbox, start=22, end=118, fill=LIME, width=5)
    d.arc(bbox, start=205, end=252, fill=(201, 247, 104, 165), width=3)
    # small orbiting orange node
    r = diameter / 2
    ang = math.radians(22)
    cx = cy = pad + r
    d.ellipse((cx + r * math.cos(ang) - 7, cy + r * math.sin(ang) - 7,
               cx + r * math.cos(ang) + 7, cy + r * math.sin(ang) + 7), fill=ORANGE)
    _TILE_CACHE[key] = tile
    return tile


def badge_tile() -> Image.Image:
    if "badge" in _TILE_CACHE:
        return _TILE_CACHE["badge"]
    s = 540
    tile = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    # concentric rings
    d.ellipse((14, 14, s - 14, s - 14), outline=(201, 247, 104, 70), width=2)
    d.arc((14, 14, s - 14, s - 14), start=210, end=320, fill=LIME, width=4)
    d.arc((34, 34, s - 34, s - 34), start=20, end=75, fill=(201, 247, 104, 125), width=3)
    # solid disc
    d.ellipse((62, 62, s - 62, s - 62), fill=LIME)
    # check mark
    pts = [(182, 265), (242, 327), (358, 200)]
    d.line(pts, fill=INK, width=31, joint="curve")
    for x, y in pts:
        d.ellipse((x - 15.5, y - 15.5, x + 15.5, y + 15.5), fill=INK)
    # label inside badge
    label = line_tile([("VERIFIED", "monob", 19, INK)], tracking=2.2)
    tile.alpha_composite(label, ((s - label.width) // 2, 359))
    _TILE_CACHE["badge"] = tile
    return tile


# ---------------------------------------------------------------------------
# Background + persistent furniture
# ---------------------------------------------------------------------------


def build_bg() -> Image.Image:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx, ny = xx / (W - 1), yy / (H - 1)
    top = np.array([9, 25, 18], dtype=np.float32)
    bottom = np.array([3, 8, 6], dtype=np.float32)
    arr = top[None, None, :] * (1 - ny[..., None]) + bottom[None, None, :] * ny[..., None]
    g1 = np.exp(-(((xx - 1610) / 680) ** 2 + ((yy - 140) / 580) ** 2))
    arr += g1[..., None] * np.array([33, 48, 17], dtype=np.float32)
    g2 = np.exp(-(((xx - 90) / 660) ** 2 + ((yy - 1040) / 500) ** 2))
    arr += g2[..., None] * np.array([34, 12, 7], dtype=np.float32)
    vig = 1 - 0.40 * (((xx - W / 2) / (W / 2)) ** 2 * 0.72 + ((yy - H / 2) / (H / 2)) ** 2 * 0.42)
    arr *= vig[..., None]
    rng = np.random.default_rng(11)
    arr += rng.normal(0, 0.95, (H, W, 1)).astype(np.float32)
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, "RGB")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for gy in range(28, H, 64):
        for gx in range(28, W, 64):
            d.ellipse((gx, gy, gx + 1, gy + 1), fill=(125, 166, 130, 56))
    img.paste(ov, (0, 0), ov)
    return img


def draw_persistent(img: Image.Image, idx: int, progress: float) -> None:
    # brand lock-up
    paste_alpha(img, mark_tile(38), 72, 44)
    put_text(
        img,
        [("AI APP ", "bold", 22, WHITE), ("RESCUE", "bold", 22, LIME), ("   BY SARA", "mono", 14, MUTED)],
        122,
        48,
    )
    put_text(
        img,
        [("FIXED-SCOPE ENGINEERING", "mono", 15, MUTED)],
        W - 72,
        55,
        anchor="rt",
        tracking=1.7,
    )
    # page footer / scene indicator
    put_text(
        img,
        [(f"0{idx + 1}  ", "monob", 15, LIME), (SECTION_LABELS[idx], "mono", 15, MUTED)],
        72,
        H - 72,
        tracking=1.35,
    )
    put_text(
        img,
        [("sd9905.github.io/ai-app-rescue", "mono", 15, DIM)],
        W - 72,
        H - 72,
        anchor="rt",
        tracking=0.7,
    )
    # progress rule
    d = ImageDraw.Draw(img)
    x0, x1, y = 72, W - 72, H - 38
    d.line((x0, y, x1, y), fill=(26, 49, 36), width=3)
    px = x0 + int((x1 - x0) * clamp(progress))
    if px > x0:
        d.line((x0, y, px, y), fill=LIME, width=3)
    # small end-cap glow
    if progress > 0.005:
        d.ellipse((px - 4, y - 4, px + 4, y + 4), fill=LIME)


# ---------------------------------------------------------------------------
# SCENE 1 — Hook
# ---------------------------------------------------------------------------


def scene_1(img, s, lead, dur):
    # kicker
    enter_text(
        img,
        [("●  ", "bold", 15, LIME), ("FIXED-SCOPE ENGINEERING RESCUE", "monob", 19, LIME)],
        96,
        166,
        s,
        0.05,
        dist=14,
        tracking=1.6,
    )

    # headline
    enter_text(img, [("Your AI-built app", "bold", 96, WHITE)], 90, 212, s, 0.10, dist=30)
    enter_text(
        img,
        [("almost", "serif", 128, LIME), (" works.", "serif", 128, WHITE)],
        90,
        330,
        s,
        0.26,
        dist=34,
    )
    enter_text(
        img,
        [("I ", "bold", 100, WHITE), ("make it work.", "bold", 100, LIME)],
        90,
        492,
        s,
        0.42,
        dist=30,
    )

    # problem chips
    chips = [
        [("●  ", "bold", 14, ORANGE), ("Build errors", "semibold", 23, SOFT)],
        [("●  ", "bold", 14, ORANGE), ("Broken flows", "semibold", 23, SOFT)],
        [("●  ", "bold", 14, ORANGE), ("Failing CI", "semibold", 23, SOFT)],
    ]
    cx = 96
    for i, parts in enumerate(chips):
        tile = pill_tile(parts, padx=22, pady=10, fill=(18, 36, 26, 255), border=(49, 76, 54, 255), radius=18)
        enter_tile(img, tile, cx, 692, s, 0.72 + i * 0.10, dist=14)
        cx += tile.width + 14

    enter_text(
        img,
        [("AI-assisted. Human-reviewed.", "mono", 19, MUTED)],
        98,
        786,
        s,
        1.05,
        dist=12,
        tracking=0.5,
    )

    # rescue.log terminal
    tx, ty, tw, th = 1030, 178, 760, 650
    enter_panel(img, tx, ty, tw, th, s, 0.28, dur=0.62, dist=34, fill=(8, 21, 15, 254), border=(44, 79, 57, 255))
    enter_text(img, [("●  ", "bold", 15, ORANGE), ("●  ", "bold", 15, (246, 192, 94, 255)), ("●  ", "bold", 15, (139, 220, 117, 255))], tx + 28, ty + 22, s, 0.50, dist=8)
    enter_text(img, [("rescue.log", "mono", 18, MUTED)], tx + 104, ty + 22, s, 0.54, dist=8)
    enter_text(img, [("BEFORE", "mono", 13, MUTED), ("  →  ", "sym", 13, MUTED), ("AFTER", "mono", 13, MUTED)], tx + tw - 28, ty + 27, s, 0.56, dist=8, anchor="rt", tracking=0.9)
    # divider
    dd = ImageDraw.Draw(img)
    dd.line((tx + 28, ty + 64, tx + tw - 28, ty + 64), fill=(29, 56, 40), width=1)

    rows = [
        ([("$ ", "monob", 24, LIME), ("npm run build", "mono", 24, WHITE)], 0.42),
        ([("✗ ", "sym", 26, ORANGE), ("build failed · 1 error", "mono", 24, ORANGE)], 0.92),
        ([("$ ", "monob", 24, LIME), ("npm test", "mono", 24, WHITE)], 1.39),
        ([("✗ ", "sym", 26, ORANGE), ("4 tests failed", "mono", 24, ORANGE)], 1.78),
        ([("… ", "mono", 24, DIM), ("reproducing · root cause found", "mono", 24, MUTED)], 2.30),
        ([("✓ ", "sym", 26, LIME), ("fix applied · 14 lines changed", "mono", 24, LIME)], 3.00),
        ([("$ ", "monob", 24, LIME), ("npm run build", "mono", 24, WHITE)], 3.25),
        ([("✓ ", "sym", 26, LIME), ("built in 4.2s", "mono", 24, LIME)], 3.50),
        ([("$ ", "monob", 24, LIME), ("npm test", "mono", 24, WHITE)], 3.75),
        ([("✓ ", "sym", 26, LIME), ("4 passed · 0 failed", "mono", 24, LIME)], 4.00),
        ([("✓ ", "sym", 26, LIME), ("PR #17 ready for review", "mono", 24, LIME)], 4.35),
    ]
    base_y = ty + 86
    line_h = 42
    for n, (parts, v) in enumerate(rows):
        k = ease_out((s - lead - v) / 0.25)
        if k > 0:
            put_text(img, parts, tx + 32, base_y + n * line_h + (1 - k) * 8, alpha=k)

    verified = pill_tile([("VERIFIED", "monob", 15, INK), ("  ✓", "sym", 15, INK)], padx=16, pady=7, fill=LIME, border=None, tracking=1.5)
    enter_tile(img, verified, tx + tw - 32 - verified.width, ty + th - 58, s, lead + 4.65, dist=12)
    # subtle audit footer line
    enter_text(img, [("Before → after. Every change accounted for.", "mono", 14, DIM)], tx + 32, ty + th - 49, s, lead + 4.72, dist=8)


# ---------------------------------------------------------------------------
# SCENE 2 — Who I am
# ---------------------------------------------------------------------------


def scene_2(img, s, lead, dur):
    # avatar + rotating ring
    ak = ease_out((s - 0.02) / 0.55)
    if ak > 0:
        ring = ring_tile(444)
        rot = ring.rotate(-(s * 11) % 360, resample=Image.Resampling.BICUBIC)
        paste_alpha(img, rot, 340 - rot.width / 2, 500 - rot.height / 2, alpha=ak)
        av = avatar_tile(380)
        paste_alpha(img, av, 150, 310 + (1 - ak) * 16, alpha=ak)

    enter_text(
        img,
        [("●  ", "bold", 15, LIME), ("HELLO — I'M SARA", "monob", 19, LIME)],
        700,
        216,
        s,
        0.04,
        dist=14,
        tracking=1.6,
    )
    enter_text(img, [("Independent developer.", "bold", 86, WHITE)], 698, 258, s, 0.12, dist=28)
    enter_text(img, [("AI App Rescue.", "serif", 112, LIME)], 698, 364, s, 0.34, dist=30)
    enter_text(
        img,
        [("I fix AI-built and hand-built web apps:", "semibold", 36, SOFT)],
        700,
        522,
        s,
        lead + 2.75,
        dist=22,
    )
    enter_text(
        img,
        [("bugs, build errors, ", "semibold", 36, SOFT), ("and failing CI.", "semibold", 36, LIME)],
        700,
        574,
        s,
        lead + 3.25,
        dist=22,
    )
    pills = [
        [("AI-built apps", "semibold", 23, WHITE)],
        [("Hand-built apps", "semibold", 23, WHITE)],
        [("Evidence-first", "semibold", 23, LIME)],
    ]
    px = 700
    for i, parts in enumerate(pills):
        tile = pill_tile(parts, padx=21, pady=10, fill=(18, 37, 27, 255), border=(49, 77, 55, 255), radius=18)
        enter_tile(img, tile, px, 646, s, lead + 4.35 + i * 0.14, dist=16)
        px += tile.width + 12

    enter_text(
        img,
        [("●  ", "bold", 12, LIME), ("2 years building and fixing AI web apps.", "mono", 19, MUTED)],
        702,
        742,
        s,
        lead + 5.0,
        dist=12,
        tracking=0.2,
    )
    # faint rule to anchor the quote
    if s > lead + 5.0:
        d = ImageDraw.Draw(img)
        k = ease_out((s - lead - 5.0) / 0.5)
        d.line((702, 794, 702 + int(150 * k), 794), fill=(86, 129, 97), width=2)


# ---------------------------------------------------------------------------
# SCENE 3 — Method
# ---------------------------------------------------------------------------


def scene_3(img, s, lead, dur):
    enter_text(
        img,
        [("●  ", "bold", 15, LIME), ("A SIMPLE, FIXED-SCOPE PROCESS", "monob", 19, LIME)],
        96,
        166,
        s,
        0.04,
        dist=14,
        tracking=1.6,
    )
    enter_text(
        img,
        [("Find the cause. Fix it. ", "bold", 82, WHITE), ("Prove it.", "serif", 96, LIME)],
        94,
        204,
        s,
        0.09,
        dist=26,
    )
    enter_text(
        img,
        [("No guessing. No rewrites. No vague hourly billing.", "regular", 28, MUTED)],
        100,
        328,
        s,
        0.28,
        dist=18,
    )

    cx = [96, 672, 1248]
    cy, cw, ch = 402, 528, 442
    starts = [0.36, 0.52, 0.68]
    labels = ["DIAGNOSE", "FIX", "PROVE"]
    titles = ["Root cause.", "Smallest clean fix.", "Evidence you can check."]
    caps = [
        "Reproduced before I touch code.",
        "Surgical diff. No rewrite.",
        "PR or patch · before/after · plain English.",
    ]

    for i in range(3):
        x = cx[i]
        enter_panel(img, x, cy, cw, ch, s, starts[i], dur=0.55, dist=28, fill=(11, 27, 19, 255), border=BORDER)
        enter_text(
            img,
            [(f"0{i + 1}", "monob", 18, LIME), ("  /  ", "mono", 15, DIM), (labels[i], "mono", 15, MUTED)],
            x + 34,
            cy + 27,
            s,
            starts[i] + 0.08,
            dist=12,
            tracking=1.25,
        )
        tstyle = "bold"
        tsize = fit_size(titles[i], tstyle, 452, start=44, minimum=32) if i < 2 else 38
        enter_text(
            img,
            [(titles[i], tstyle, tsize, WHITE)],
            x + 33,
            cy + 58,
            s,
            starts[i] + 0.12,
            dist=16,
        )
        # inner inset
        inset = rounded_tile(468, 176, 16, (8, 20, 14, 255), (27, 51, 37, 255), 1)
        enter_tile(img, inset, x + 30, cy + 122, s, starts[i] + 0.17, dist=16)
        enter_text(
            img,
            [(caps[i], "regular", 22 if i == 2 else 24, MUTED)],
            x + 34,
            cy + 336,
            s,
            starts[i] + 0.25,
            dist=12,
        )

    # Card 1 inset: diagnosis
    x0 = cx[0]
    y0 = cy + 122
    enter_text(img, [("$ ", "monob", 21, LIME), ("npm run build", "mono", 21, WHITE)], x0 + 50, y0 + 18, s, starts[0] + 0.32, dist=10)
    enter_text(img, [("✗ ", "sym", 22, ORANGE), ("exit code 1", "mono", 21, ORANGE)], x0 + 50, y0 + 58, s, starts[0] + 0.48, dist=10)
    enter_text(img, [("→ ", "mono", 21, LIME), ("stale lockfile", "mono", 21, WHITE)], x0 + 50, y0 + 112, s, lead + 0.95, dist=10)

    # Card 2 inset: diff
    x1 = cx[1]
    y1 = cy + 122
    red_bar = rounded_tile(450, 38, 9, (37, 20, 15, 255), (77, 40, 27, 255), 1)
    green_bar = rounded_tile(450, 38, 9, (15, 41, 26, 255), (40, 84, 55, 255), 1)
    enter_tile(img, red_bar, x1 + 40, y1 + 24, s, starts[1] + 0.28, dist=10)
    enter_tile(img, green_bar, x1 + 40, y1 + 72, s, starts[1] + 0.36, dist=10)
    enter_text(img, [("-  ", "monob", 21, ORANGE), ("lockfile@2", "mono", 21, (255, 168, 142, 255))], x1 + 58, y1 + 33, s, starts[1] + 0.34, dist=8)
    enter_text(img, [("+  ", "monob", 21, LIME), ("lockfile@3", "mono", 21, LIME)], x1 + 58, y1 + 81, s, starts[1] + 0.42, dist=8)
    enter_text(img, [("14 lines changed", "mono", 20, MUTED)], x1 + 52, y1 + 128, s, starts[1] + 0.55, dist=8)

    # Card 3 inset: checklist (sync with "prove it")
    x2 = cx[2]
    y2 = cy + 122
    checks = ["build passes", "4 tests passed", "PR ready for review"]
    for j, text in enumerate(checks):
        enter_text(
            img,
            [("✓ ", "sym", 24, LIME), (text, "mono", 21, WHITE)],
            x2 + 52,
            y2 + 18 + j * 40,
            s,
            lead + 4.55 + j * 0.48,
            dist=10,
        )
    stamp = pill_tile([("VERIFIED", "monob", 14, INK), ("  ✓", "sym", 14, INK)], padx=14, pady=6, fill=LIME, border=None, tracking=1.3)
    enter_tile(img, stamp, x2 + 30 + 468 - 12 - stamp.width, y2 + 126, s, lead + 6.15, dist=12)


# ---------------------------------------------------------------------------
# SCENE 4 — Toolbox
# ---------------------------------------------------------------------------


def scene_4(img, s, lead, dur):
    enter_text(
        img,
        [("●  ", "bold", 15, LIME), ("THE TOOLBOX", "monob", 19, LIME)],
        96,
        166,
        s,
        0.04,
        dist=14,
        tracking=1.6,
    )
    enter_text(
        img,
        [("Your stack. ", "bold", 86, WHITE), ("My toolbox.", "serif", 104, LIME)],
        94,
        204,
        s,
        0.09,
        dist=26,
    )
    enter_text(
        img,
        [("From the first failing build to the final deploy.", "regular", 28, MUTED)],
        100,
        326,
        s,
        0.28,
        dist=18,
    )

    cx = [96, 672, 1248]
    cy, cw, ch = 402, 528, 354
    badges = ["TS", "PY", "CI"]
    labels = ["FRONTEND & FULL-STACK", "BACKEND & SCRIPTS", "BUILD & DELIVERY"]
    titles = ["TypeScript / JavaScript", "Python", "GitHub Actions"]
    bodies = [
        ["Next.js · React · Node", "Vite · Express"],
        ["FastAPI · Flask", "scripts & data pipelines"],
        ["CI workflows · build", "& deploy config"],
    ]
    starts = [0.36, 0.52, 0.68]
    for i in range(3):
        x = cx[i]
        enter_panel(img, x, cy, cw, ch, s, starts[i], dur=0.55, dist=28, fill=(11, 27, 19, 255), border=BORDER)
        enter_text(
            img,
            [(f"0{i + 1}", "monob", 17, LIME), ("  /  ", "mono", 14, DIM), (labels[i], "mono", 14, MUTED)],
            x + 32,
            cy + 29,
            s,
            starts[i] + 0.08,
            dist=12,
            tracking=1.15,
        )
        # little badge top-right
        badge = rounded_tile(54, 54, 15, (17, 37, 26, 255), (55, 95, 67, 255), 1)
        enter_tile(img, badge, x + cw - 32 - 54, cy + 24, s, starts[i] + 0.10, dist=10)
        enter_text(img, [(badges[i], "monob", 20, LIME)], x + cw - 32 - 27, cy + 39, s, starts[i] + 0.12, anchor="ct", dist=10)

        ts = fit_size(titles[i], "bold", 430, start=44, minimum=32)
        enter_text(img, [(titles[i], "bold", ts, WHITE)], x + 31, cy + 67, s, starts[i] + 0.14, dist=16)
        enter_text(img, [(bodies[i][0], "regular", 25, SOFT)], x + 33, cy + 138, s, starts[i] + 0.25, dist=12)
        enter_text(img, [(bodies[i][1], "regular", 25, MUTED)], x + 33, cy + 172, s, starts[i] + 0.30, dist=12)

        # short lime rule at bottom
        if s > starts[i] + 0.32:
            k = ease_out((s - starts[i] - 0.32) / 0.5)
            dd = ImageDraw.Draw(img)
            dd.line((x + 33, cy + ch - 40, x + 33 + int(64 * k), cy + ch - 40), fill=(105, 153, 102), width=2)

    # "also in the toolbox" row
    enter_text(
        img,
        [("ALSO IN THE TOOLBOX", "monob", 15, MUTED)],
        96,
        820,
        s,
        lead + 2.45,
        dist=12,
        tracking=1.5,
    )
    extra = ["Rust", ".NET", "Supabase", "Stellar / Soroban"]
    ex = 400
    for i, label in enumerate(extra):
        tile = pill_tile([(label, "semibold", 21, SOFT)], padx=20, pady=8, fill=(15, 32, 23, 255), border=(44, 75, 54, 255), radius=17)
        enter_tile(img, tile, ex, 810, s, lead + 2.6 + i * 0.13, dist=12)
        ex += tile.width + 12


# ---------------------------------------------------------------------------
# SCENE 5 — Receipts
# ---------------------------------------------------------------------------


def scene_5(img, s, lead, dur):
    enter_text(
        img,
        [("●  ", "bold", 15, LIME), ("PUBLIC WORK · VERIFIED ON GITHUB", "monob", 19, LIME)],
        96,
        166,
        s,
        0.04,
        dist=14,
        tracking=1.6,
    )
    enter_text(
        img,
        [("Receipts,", "bold", 92, WHITE), (" not adjectives.", "serif", 104, LIME)],
        94,
        204,
        s,
        0.09,
        dist=26,
    )
    enter_text(
        img,
        [("Public projects. Real tests. Evidence you can check.", "regular", 28, MUTED)],
        100,
        328,
        s,
        0.28,
        dist=18,
    )

    cards = [
        {
            "tag": "RUST · SOROBAN · STELLAR",
            "title": "OrbitMeter",
            "desc": ["Policy-scoped payment vault", "for AI agents on Stellar."],
            "metrics": [("9", "verified txs"), ("8", "passing tests")],
            "metric_size": 82,
            "foot": "Live on Stellar Testnet",
            "repo": "github.com/SD9905/orbit-meter  ·  9e2f410",
        },
        {
            "tag": ".NET · UPSTREAM OSS",
            "title": "BYTEX",
            "desc": ["Community strategy PR for", "a .NET trading engine."],
            "metrics": [("65/65", "tests observed"), ("2×", "reproduced")],
            "metric_size": 58,
            "foot": "Public run report",
            "repo": "github.com/BYTEX-TRADE/bytex/pull/2326",
        },
        {
            "tag": "STATIC WEB · AGENTIC UI",
            "title": "Open Grants Desk",
            "desc": ["Two linked, browser-native", "agentic web apps."],
            "metrics": [("2", "linked sites"), ("$0", "hosting")],
            "metric_size": 82,
            "foot": "Conformance suite included",
            "repo": "github.com/SD9905/open-grants-desk  ·  2d2ac8b",
        },
    ]
    starts = [0.36, lead + 3.15, lead + 5.08]
    cx = [96, 672, 1248]
    cy, cw, ch = 400, 528, 438

    for i, c in enumerate(cards):
        x = cx[i]
        enter_panel(img, x, cy, cw, ch, s, starts[i], dur=0.58, dist=30, fill=(11, 27, 19, 255), border=BORDER)
        enter_text(img, [(c["tag"], "mono", 15, LIME)], x + 32, cy + 28, s, starts[i] + 0.10, dist=12, tracking=1.05)
        enter_text(img, [(c["title"], "bold", 43, WHITE)], x + 31, cy + 57, s, starts[i] + 0.13, dist=16)
        enter_text(img, [(c["desc"][0], "regular", 25, SOFT)], x + 33, cy + 125, s, starts[i] + 0.22, dist=14)
        enter_text(img, [(c["desc"][1], "regular", 25, MUTED)], x + 33, cy + 158, s, starts[i] + 0.27, dist=14)

        # metrics
        ms = c["metric_size"]
        for j, (val, label) in enumerate(c["metrics"]):
            mx = x + (32 if j == 0 else 270)
            enter_text(img, [(val, "bold", ms, LIME)], mx - 3, cy + 210, s, starts[i] + 0.36 + j * 0.08, dist=18)
            enter_text(img, [(label, "mono", 17, MUTED)], mx + 2, cy + 310, s, starts[i] + 0.42 + j * 0.08, dist=10, tracking=0.3)

        # footer with check
        enter_text(
            img,
            [("✓  ", "sym", 18, LIME), (c["foot"], "semibold", 20, SOFT)],
            x + 32,
            cy + 368,
            s,
            starts[i] + 0.55,
            dist=10,
        )
        # real repo receipt — the exact URLs also go in the post description
        enter_text(
            img,
            [("↗  ", "sym", 16, LIME), (c["repo"], "mono", 15, MUTED)],
            x + 32,
            cy + 399,
            s,
            starts[i] + 0.62,
            dist=10,
            tracking=0.15,
        )
        # top-right small arrow
        enter_text(img, [("↗", "sym", 22, DIM)], x + cw - 30, cy + 24, s, starts[i] + 0.15, anchor="rt", dist=8)

    # little green/orange dot rhythm along the top to suggest "verified"
    if s > starts[2] + 0.8:
        dd = ImageDraw.Draw(img)
        k = ease_out((s - starts[2] - 0.8) / 0.5)
        dd.line((96, 868, 96 + int(160 * k), 868), fill=(105, 153, 102), width=2)
        put_text(
            img,
            [("All public on GitHub — ", "mono", 16, DIM), ("github.com/SD9905", "mono", 16, MUTED)],
            272,
            858,
            alpha=k,
            tracking=0.4,
        )


# ---------------------------------------------------------------------------
# SCENE 6 — Promise
# ---------------------------------------------------------------------------


def scene_6(img, s, lead, dur):
    # big faint rings for momentum
    enter_text(
        img,
        [("●  ", "bold", 15, LIME), ("THE PROMISE", "monob", 19, LIME)],
        96,
        158,
        s,
        0.04,
        dist=14,
        tracking=1.6,
    )
    enter_text(img, [("Fixed scope.", "bold", 126, WHITE)], 90, 206, s, lead + 0.00, dist=34)
    enter_text(img, [("Tested fixes.", "serif", 142, LIME)], 90, 346, s, lead + 0.95, dist=36)
    enter_text(img, [("Evidence you can check.", "bold", 98, WHITE)], 92, 548, s, lead + 2.00, dist=30)

    # badge
    bk = ease_out((s - lead - 2.05) / 0.5)
    if bk > 0:
        badge = badge_tile()
        bx = 1600 - badge.width / 2
        by = 506 - badge.height / 2 + (1 - bk) * 22
        paste_alpha(img, badge, bx, by, alpha=bk)
        put_text(
            img,
            [("EVIDENCE, NOT PROMISES", "mono", 16, MUTED)],
            1600,
            786,
            alpha=bk,
            anchor="ct",
            tracking=1.8,
        )
        # thin rays next to badge
        if bk > 0.3:
            dd = ImageDraw.Draw(img)
            dd.line((1600 - 76, 818, 1600 + 76, 818), fill=(42, 77, 55), width=1)


# ---------------------------------------------------------------------------
# SCENE 7 — CTA
# ---------------------------------------------------------------------------


def scene_7(img, s, lead, dur):
    # warm centre glow + maybe bottom accent
    glow = glow_tile(1200, color=LIME, max_alpha=62)
    paste_alpha(img, glow, 960 - 600, 320 - 600, alpha=0.78)

    # logo
    mk = ease_out((s - 0.02) / 0.55)
    if mk > 0:
        paste_alpha(img, mark_tile(126), 960 - 63, 96 + (1 - mk) * 18, alpha=mk)

    enter_text(
        img,
        [("AI APP ", "bold", 92, WHITE), ("RESCUE", "bold", 92, LIME)],
        960,
        246,
        s,
        0.10,
        dist=28,
        anchor="ct",
    )
    enter_text(
        img,
        [("BY SARA", "mono", 20, MUTED)],
        960,
        376,
        s,
        0.26,
        dist=12,
        anchor="ct",
        tracking=2.3,
    )
    enter_text(
        img,
        [("Your app ", "serif", 86, WHITE), ("almost", "serif", 86, LIME), (" works.", "serif", 86, WHITE)],
        960,
        448,
        s,
        lead + 0.66,
        dist=28,
        anchor="ct",
    )
    enter_text(
        img,
        [("I make it work.", "bold", 108, LIME)],
        960,
        553,
        s,
        lead + 2.52,
        dist=30,
        anchor="ct",
    )

    # CTA button
    cta = pill_tile(
        [("Hire me on Fiverr", "bold", 30, INK), ("   —   ", "bold", 30, (35, 68, 36, 255)), ("@sara9905", "bold", 30, INK)],
        padx=38,
        pady=17,
        fill=LIME,
        border=None,
        radius=48,
    )
    enter_tile(img, cta, 960 - cta.width / 2, 704, s, lead + 3.05, dist=24)
    # tiny glow under CTA
    if s > lead + 3.05:
        k = ease_out((s - lead - 3.05) / 0.5)
        g = glow_tile(420, color=ORANGE, max_alpha=30)
        paste_alpha(img, g, 960 - 210, 757 - 210, alpha=k * 0.65)

    enter_text(
        img,
        [("sd9905.github.io/ai-app-rescue", "mono", 25, SOFT)],
        960,
        812,
        s,
        lead + 3.24,
        dist=14,
        anchor="ct",
    )
    enter_text(
        img,
        [
            ("●  ", "bold", 11, LIME),
            ("built on GitHub Actions", "mono", 17, SOFT),
            ("   ·   ", "mono", 17, DIM),
            ("github.com/SD9905/ai-app-rescue", "mono", 17, MUTED),
        ],
        960,
        846,
        s,
        lead + 3.42,
        dist=10,
        anchor="ct",
        tracking=0.6,
    )
    enter_text(
        img,
        [("fixed scope  ·  tested fix  ·  evidence you can check", "mono", 15, DIM)],
        960,
        884,
        s,
        lead + 3.50,
        dist=10,
        anchor="ct",
        tracking=1.3,
    )


# ---------------------------------------------------------------------------
# Schedule, frames, fades
# ---------------------------------------------------------------------------


def trim_voice(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    nz = np.where(np.abs(x) > 0.025)[0]
    a = max(0, int(nz[0] - 0.02 * SR))
    b = min(len(x), int(nz[-1] + 0.05 * SR))
    y = x[a:b].copy()
    f = int(0.008 * SR)
    y[:f] *= np.linspace(0, 1, f, dtype=np.float32)
    y[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
    y /= max(1e-6, float(np.max(np.abs(y))))
    return (y * 0.80).astype(np.float32)


def ensure_voices() -> None:
    """Regenerate missing voice WAVs from the embedded script using flite.

    The GitHub Actions build only commits text + code; its ffmpeg (with
    libflite) records the seven lines before the render.
    """
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    for i, line in enumerate(TTS_SCRIPTS, 1):
        wav = AUDIO_DIR / f"vo_{i:02d}.wav"
        txt = AUDIO_DIR / f"vo_{i:02d}.txt"
        if not txt.exists():
            txt.write_text(line + "\n", encoding="utf-8")
        if wav.exists():
            continue
        print(f"[tts] generating {wav.name} with flite/slt ...", flush=True)
        subprocess.run(
            [
                FFMPEG,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"flite=textfile={txt.name}:voice=slt",
                "-ar",
                str(SR),
                "-ac",
                "1",
                wav.name,
            ],
            cwd=str(AUDIO_DIR),
            check=True,
        )


def build_schedule():
    ensure_voices()
    voices = [trim_voice(AUDIO_DIR / f) for f in VOICE_FILES]
    scenes = []
    t = 0.0
    for i, voice in enumerate(voices):
        d = len(voice) / SR
        scenes.append(
            {
                "index": i,
                "start": t,
                "lead": LEADS[i],
                "vstart": t + LEADS[i],
                "vend": t + LEADS[i] + d,
                "dur": LEADS[i] + d + TAILS[i],
                "end": t + LEADS[i] + d + TAILS[i],
                "voice": voice,
            }
        )
        t += scenes[-1]["dur"]
    return scenes, voices


_SCHEDULE = None


def get_schedule():
    global _SCHEDULE
    if _SCHEDULE is None:
        _SCHEDULE = build_schedule()
    return _SCHEDULE


def scene_at(t: float):
    scenes, _ = get_schedule()
    for sc in scenes:
        if t < sc["end"] - 1e-9:
            return sc
    return scenes[-1]


def render_frame(t: float) -> Image.Image:
    scenes, _ = get_schedule()
    sc = scene_at(t)
    s = t - sc["start"]
    img = _SCENE_CACHE.get("bg")
    if img is None:
        img = build_bg()
        _SCENE_CACHE["bg"] = img
    frame = img.copy()
    idx = sc["index"]
    lead = sc["lead"]
    if idx == 0:
        scene_1(frame, s, lead, sc["dur"])
    elif idx == 1:
        scene_2(frame, s, lead, sc["dur"])
    elif idx == 2:
        scene_3(frame, s, lead, sc["dur"])
    elif idx == 3:
        scene_4(frame, s, lead, sc["dur"])
    elif idx == 4:
        scene_5(frame, s, lead, sc["dur"])
    elif idx == 5:
        scene_6(frame, s, lead, sc["dur"])
    else:
        scene_7(frame, s, lead, sc["dur"])
    if idx < 6:
        draw_persistent(frame, idx, t / scenes[-1]["end"])

    # Fade to near-black at the start, at cuts, and at the end.
    k = 1.0
    if t < 0.55:
        k = min(k, smooth(t / 0.55))
    rem = scenes[-1]["end"] - t
    if rem < 1.15:
        k = min(k, smooth(rem / 1.15))
    if idx > 0 and s < 0.18:
        k = min(k, smooth(s / 0.18))
    if idx < 6 and s > sc["dur"] - 0.14:
        k = min(k, smooth((sc["dur"] - s) / 0.14))
    if k < 0.999:
        frame = Image.blend(NOISE, frame, k)
    return frame


# ---------------------------------------------------------------------------
# Audio — voiceover + a subtle original ambient bed
# ---------------------------------------------------------------------------


def _midi(m: float) -> float:
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def synth_music(total: float, scenes) -> np.ndarray:
    """Return stereo float32 array (n, 2). Original, restrained, no samples."""
    n = int(round(total * SR))
    L = np.zeros(n, dtype=np.float32)
    R = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(2026)

    # A slow, warm progression: Dm9 — Bbmaj7 — Fmaj7 — Cadd9
    chords = [
        {"bass": 38, "notes": [50, 53, 57, 60, 64]},
        {"bass": 34, "notes": [46, 53, 57, 62]},
        {"bass": 41, "notes": [53, 57, 60, 64]},
        {"bass": 36, "notes": [48, 52, 55, 62]},
    ]
    chord_dur = 3.2
    t_global = np.arange(n, dtype=np.float32) / SR

    # ---- pad ----
    for ci, t0 in enumerate(np.arange(0.0, total + chord_dur, chord_dur)):
        ch = chords[ci % len(chords)]
        start = int(t0 * SR)
        if start >= n:
            break
        length = min(n - start, int((chord_dur + 1.2) * SR))
        t = np.arange(length, dtype=np.float32) / SR
        # slow attack/release
        env = np.ones(length, dtype=np.float32)
        a = int(0.85 * SR)
        r = int(1.15 * SR)
        env[: min(a, length)] = np.linspace(0, 1, min(a, length), dtype=np.float32) ** 1.5
        if length > r:
            env[-r:] = (np.linspace(1, 0, r, dtype=np.float32) ** 1.4)
        env *= 0.9 + 0.1 * np.sin(2 * np.pi * 0.13 * (t + t0))
        for ni, m in enumerate(ch["notes"]):
            f = _midi(m)
            det = 1.0 + (0.0007 if ni % 2 else -0.0007)
            ph = 2 * np.pi * f * det * t + (0.4 * ni)
            sig = (
                np.sin(ph)
                + 0.19 * np.sin(2 * ph + 0.7)
                + 0.07 * np.sin(3 * ph + 0.2)
            ).astype(np.float32)
            pan = 0.5 + 0.28 * math.sin(ni * 1.7 + ci * 0.5)
            lv = 0.030
            segL = sig * env * (1 - pan) * lv
            segR = sig * env * pan * lv
            L[start:start + length] += segL
            R[start:start + length] += segR

        # ---- sub bass ----
        fb = _midi(ch["bass"])
        t = np.arange(length, dtype=np.float32) / SR
        envb = np.ones(length, dtype=np.float32)
        ab = int(0.12 * SR)
        envb[: min(ab, length)] = np.linspace(0, 1, min(ab, length), dtype=np.float32)
        rb = int(0.8 * SR)
        if length > rb:
            envb[-rb:] = np.linspace(1, 0, rb, dtype=np.float32) ** 1.3
        sub = (np.sin(2 * np.pi * fb * t) + 0.15 * np.sin(4 * np.pi * fb * t)).astype(np.float32)
        L[start:start + length] += sub * envb * 0.068
        R[start:start + length] += sub * envb * 0.068

    # ---- soft plucked arpeggio ----
    bpm = 96.0
    step = 60.0 / bpm / 2.0
    pattern = [0, 2, None, 1, 3, None, 2, 4, None, 1, 3, None, 0, 2, 4, None]
    arpL = np.zeros(n, dtype=np.float32)
    arpR = np.zeros(n, dtype=np.float32)
    nsteps = int(total / step) + 1
    for st in range(nsteps):
        t0 = st * step
        if t0 >= total:
            break
        ch = chords[int(t0 // chord_dur) % len(chords)]
        pool = [m + 12 for m in ch["notes"]] + [m + 24 for m in ch["notes"]]
        pick = pattern[st % len(pattern)]
        if pick is None:
            continue
        m = pool[pick % len(pool)]
        f = _midi(m)
        start = int(t0 * SR)
        dur = 0.70
        length = min(n - start, int(dur * SR))
        t = np.arange(length, dtype=np.float32) / SR
        env = (1 - np.exp(-t / 0.010)) * np.exp(-t / 0.155)
        sig = (np.sin(2 * np.pi * f * t) + 0.22 * np.sin(4 * np.pi * f * t + 0.6)).astype(np.float32) * env
        pan = 0.5 + 0.35 * math.sin(st * 0.9)
        vol = 0.055 if st % 8 != 0 else 0.065
        arpL[start:start + length] += sig * (1 - pan) * vol
        arpR[start:start + length] += sig * pan * vol
        # a short, quiet echo
        for delay_s, g in ((0.34, 0.24), (0.68, 0.10)):
            st2 = start + int(delay_s * SR)
            if st2 < n:
                ln = min(length, n - st2)
                arpL[st2:st2 + ln] += sig[:ln] * (1 - pan) * vol * g
                arpR[st2:st2 + ln] += sig[:ln] * pan * vol * g

    L += arpL
    R += arpR

    # ---- soft transition air / whoosh at scene starts ----
    for sc in scenes[1:]:
        b = sc["start"]
        dur = 0.72
        start = max(0, int((b - 0.52) * SR))
        length = min(n - start, int(dur * SR))
        if length <= 0:
            continue
        t = np.arange(length, dtype=np.float32) / SR
        env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2
        noise = rng.normal(0, 1, length).astype(np.float32)
        # cheap low-pass: moving average
        win = 240
        cs = np.cumsum(np.insert(noise, 0, 0.0))
        lp = (cs[win:] - cs[:-win]) / win
        lp = np.pad(lp, (0, length - len(lp)), mode="edge")
        lp /= max(1e-6, float(np.max(np.abs(lp))))
        panliness = 0.5 + 0.25 * np.sin(np.linspace(0, 2 * np.pi, length, dtype=np.float32))
        L[start:start + length] += lp * env * 0.050 * (1 - panliness * 0.5)
        R[start:start + length] += lp * env * 0.050 * (0.5 + panliness * 0.5)

    out = np.stack([L, R], axis=1)
    # gentle global fade-in / fade-out
    fi = int(0.6 * SR)
    out[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)[:, None]
    fo = int(1.6 * SR)
    out[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)[:, None]
    return out


def write_wav(path: Path, stereo: np.ndarray, sr=SR):
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(stereo, -1.0, 1.0)
    pcm = (pcm * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def build_audio():
    scenes, voices = get_schedule()
    total = scenes[-1]["end"]
    n = int(round(total * SR))

    voice = np.zeros(n, dtype=np.float32)
    for sc, v in zip(scenes, voices):
        i0 = int(round(sc["vstart"] * SR))
        i1 = min(n, i0 + len(v))
        voice[i0:i1] += v[: i1 - i0]

    # Light shared high-pass to remove flite low-end rumble.
    # y[n] = a * (y[n-1] + x[n] - x[n-1]); a ~= RC / (RC + dt)
    fc = 75.0
    a = 1.0 / (1.0 + 2 * math.pi * fc / SR)
    hp = np.empty_like(voice)
    prev_x = 0.0
    prev_y = 0.0
    # vectorised loop would be slower; a simple FFT high-pass is faster and
    # avoids any causal drift.
    spec = np.fft.rfft(voice)
    freqs = np.fft.rfftfreq(len(voice), 1 / SR)
    gain = 1.0 / np.sqrt(1.0 + (fc / np.maximum(freqs, 1e-6)) ** 4)
    voice_hp = np.fft.irfft(spec * gain, n=len(voice)).astype(np.float32)

    music = synth_music(total, scenes)

    # Duck the music under speech (soft, slow envelope).
    win = int(SR * 0.22)
    absv = np.abs(voice_hp)
    cs = np.cumsum(np.insert(absv.astype(np.float64), 0, 0.0))
    env = (cs[win:] - cs[:-win]) / win
    env = np.pad(env, (0, max(0, n - len(env))), mode="edge")[:n]
    env = env / max(1e-6, float(np.percentile(env, 97)))
    env = np.clip(env, 0.0, 1.0)
    # smooth envelope a bit
    k = int(SR * 0.12)
    kern = np.hanning(k)
    kern /= kern.sum()
    env_s = np.convolve(env, kern, mode="same").astype(np.float32)
    duck = 1.0 - 0.47 * env_s
    music[:, 0] *= duck
    music[:, 1] *= duck

    vr = float(np.sqrt(np.mean(voice_hp ** 2)))
    mr = float(np.sqrt(np.mean(music ** 2)))
    target = vr * 0.27
    music *= target / max(mr, 1e-7)

    mix = music.astype(np.float32).copy()
    mix[:, 0] += voice_hp * 0.98
    mix[:, 1] += voice_hp * 0.98
    # global fade edges
    fi = int(0.45 * SR)
    mix[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)[:, None]
    fo = int(1.15 * SR)
    mix[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)[:, None]
    peak = float(np.max(np.abs(mix)))
    if peak > 0:
        mix *= 0.90 / peak

    mix_path = VIDEO_DIR / "promo_mix.wav"
    write_wav(mix_path, mix)
    norm_path = VIDEO_DIR / "promo_mix_norm.wav"
    cmd = [
        FFMPEG,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(mix_path),
        "-af",
        "loudnorm=I=-15:TP=-1.3:LRA=11",
        "-ar",
        str(SR),
        "-c:a",
        "pcm_s16le",
        str(norm_path),
    ]
    subprocess.run(cmd, check=True)
    print(f"[audio] voice RMS {vr:.3f}, music RMS {mr:.3f}, mix peak {peak:.3f}")
    print(f"[audio] wrote {mix_path.name} and {norm_path.name}")
    return norm_path


def write_srt():
    scenes, _ = get_schedule()

    def ts(t):
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    import textwrap

    lines = []
    for i, (sc, text) in enumerate(zip(scenes, SCRIPT_CLEAN), 1):
        wrapped = "\n".join(textwrap.wrap(text, width=54))
        lines += [str(i), f"{ts(sc['vstart'])} --> {ts(sc['vend'])}", wrapped, ""]
    out = VIDEO_DIR / "AI_App_Rescue_Promo_en.srt"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"[srt] wrote {out.name}")


# ---------------------------------------------------------------------------
# Stills / contact sheet
# ---------------------------------------------------------------------------


def make_stills(times):
    STILLS_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for t in times:
        frame = render_frame(t)
        p = STILLS_DIR / f"still_{t:05.2f}.png"
        frame.save(p)
        paths.append(p)
        print(f"[still] {t:5.2f}s -> {p.name}")
    return paths


def make_contact(paths, out_name="contact.png", cols=3, thumb_w=640):
    thumb_h = int(round(thumb_w * H / W))
    rows = math.ceil(len(paths) / cols)
    sheet = Image.new("RGB", (cols * thumb_w, rows * thumb_h), (8, 16, 12))
    for i, p in enumerate(paths):
        im = Image.open(p).convert("RGB").resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(im, ((i % cols) * thumb_w, (i // cols) * thumb_h))
    out = STILLS_DIR / out_name
    sheet.save(out)
    print(f"[contact] wrote {out}")
    return out


# ---------------------------------------------------------------------------
# Video render
# ---------------------------------------------------------------------------


def render_video(mix_path: Path):
    scenes, _ = get_schedule()
    total = scenes[-1]["end"]
    n_frames = int(round(total * FPS))
    # use exactly n_frames/FPS for both tracks
    actual_total = n_frames / FPS
    print(f"[render] {n_frames} frames @ {FPS} fps = {actual_total:.2f}s")
    out = VIDEO_DIR / "AI_App_Rescue_Promo_1080p.mp4"
    cmd = [
        FFMPEG,
        "-y",
        "-hide_banner",
        "-loglevel",
        "warning",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-i",
        str(mix_path),
        "-t",
        f"{actual_total:.4f}",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-profile:v",
        "high",
        "-level",
        "4.1",
        "-g",
        "60",
        "-movflags",
        "+faststart",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-metadata",
        "title=AI App Rescue — Your app almost works. I make it work.",
        "-metadata",
        "artist=AI App Rescue by Sara",
        str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    try:
        for i in range(n_frames):
            frame = render_frame(i / FPS)
            proc.stdin.write(frame.tobytes())
            if i % 150 == 0:
                print(f"[render] frame {i}/{n_frames}  ({time.time() - t0:.0f}s)", flush=True)
    finally:
        if proc.stdin:
            proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise SystemExit(f"ffmpeg failed with exit code {rc}")
    print(f"[render] wrote {out} in {time.time() - t0:.0f}s")
    return out


def main():
    if not VIDEO_DIR.exists():
        VIDEO_DIR.mkdir(parents=True)
    p = argparse.ArgumentParser()
    p.add_argument("--stills", help="comma-separated times in seconds")
    p.add_argument("--contact", action="store_true", help="make a contact sheet from stills")
    p.add_argument("--contact-out", default="contact.png")
    p.add_argument("--audio-only", action="store_true")
    p.add_argument("--render", action="store_true")
    p.add_argument("--poster", action="store_true", help="write promo poster and end-card stills")
    args = p.parse_args()

    if args.stills:
        times = [float(x) for x in args.stills.split(",") if x.strip()]
        paths = make_stills(times)
        if args.contact:
            make_contact(paths, args.contact_out)
        return

    if args.audio_only:
        build_audio()
        write_srt()
        return

    if args.poster:
        STILLS_DIR.mkdir(parents=True, exist_ok=True)
        poster_t = 6.15
        end_t = 50.6
        render_frame(poster_t).save(VIDEO_DIR / "AI_App_Rescue_Promo_poster.png")
        render_frame(end_t).save(VIDEO_DIR / "AI_App_Rescue_Promo_endcard.png")
        print("[poster] wrote poster and end-card PNGs")
        return

    if args.render:
        mix = build_audio()
        write_srt()
        render_video(mix)
        STILLS_DIR.mkdir(parents=True, exist_ok=True)
        render_frame(6.15).save(VIDEO_DIR / "AI_App_Rescue_Promo_poster.png")
        render_frame(50.6).save(VIDEO_DIR / "AI_App_Rescue_Promo_endcard.png")
        print("[poster] wrote poster and end-card PNGs")
        return

    p.print_help()


if __name__ == "__main__":
    main()
