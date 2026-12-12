"""Motion design for Nexus posts: animate a card (cards.py spec) or a real photo into a short MP4 (1080x1080, 30 fps).

  python motion.py spec.json out.mp4 [--seconds 6]          # animated card: staged band reveal, light sweep, slow push-in
  python motion.py --photo photo.jpg --text "Headline" out.mp4 [--accent green] [--seconds 6]   # Ken Burns + text over a photo

Needs: pip install pillow numpy imageio-ffmpeg   (imageio-ffmpeg ships its own ffmpeg binary; a system ffmpeg is used if present).
You may also write your own Pillow frame script for a one-off idea and pipe frames through `encode(frames, out)`.
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import cards

S = 1080
FPS = 30


def ffmpeg_exe():
    p = shutil.which("ffmpeg")
    if p:
        return p
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def encode(frames, out):
    """frames: iterable of PIL RGB images (S x S) -> H.264 mp4 that Telegram plays inline."""
    tmp = tempfile.mkdtemp()
    for i, fr in enumerate(frames):
        fr.save(os.path.join(tmp, f"f{i:04d}.png"))
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(tmp, "f%04d.png"),
           "-vf", "format=yuv420p", "-c:v", "libx264", "-crf", "20", "-movflags", "+faststart", "-an", out]
    subprocess.run(cmd, check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def ease(t):  # easeOutCubic
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def card_frames(spec, seconds=6.0):
    final = cards.render_any(spec).convert("RGB").resize((S, S), Image.LANCZOS)
    arr = np.asarray(final).astype(np.float32)
    bg = np.asarray(Image.new("RGB", (S, S), cards.BG)).astype(np.float32)
    acc = np.array(cards.ACCENTS.get(spec.get("accent", "green"), cards.ACCENTS["green"])[0]
                   if isinstance(spec.get("accent", "green"), str) else spec["accent"], np.float32)
    n = int(seconds * FPS)
    bands = 6
    bh = S // bands
    frames = []
    for i in range(n):
        t = i / FPS
        out = bg.copy()
        for b in range(bands):
            start = 0.25 + b * 0.22          # staggered reveal, top -> bottom
            p = ease((t - start) / 0.7)
            if p <= 0:
                continue
            y0, y1 = b * bh, S if b == bands - 1 else (b + 1) * bh
            shift = int((1 - p) * 90)         # slide up while fading in
            src = arr[y0:y1]
            if shift:
                src = np.roll(src, -shift, axis=0)
                src[-shift:] = bg[y0:y1][-shift:]
            out[y0:y1] = bg[y0:y1] * (1 - p) + src * p
        # light sweep across once the layout is in
        sw = (t - 1.9) / 0.9
        if 0 <= sw <= 1:
            x = int(-200 + sw * (S + 400))
            xs = np.arange(S, dtype=np.float32)[None, :]
            glow = np.exp(-((xs - x) / 90.0) ** 2)[..., None] * 0.22
            out = out + glow * acc[None, None, :]
        im = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
        z = 1.0 + 0.035 * (t / seconds)       # slow push-in
        if z > 1.0001:
            w = int(S / z)
            o = (S - w) // 2
            im = im.crop((o, o, o + w, o + w)).resize((S, S), Image.LANCZOS)
        frames.append(im)
    return frames


def photo_frames(photo, text, accent="green", seconds=6.0):
    img = Image.open(photo).convert("RGB")
    side = min(img.size)
    img = img.crop(((img.width - side) // 2, (img.height - side) // 2,
                    (img.width + side) // 2, (img.height + side) // 2)).resize((int(S * 1.15), int(S * 1.15)), Image.LANCZOS)
    acc = cards.ACCENTS.get(accent, cards.ACCENTS["green"])[0]
    font = ImageFont.truetype(cards.FONT, 74)
    try:
        font.set_variation_by_name("ExtraBold")
    except Exception:
        pass
    n = int(seconds * FPS)
    frames = []
    words = text.split()
    for i in range(n):
        t = i / FPS
        k = t / seconds
        sc = 1.0 + 0.0  # pan/zoom inside the oversized image
        off = int((img.width - S) * (0.2 + 0.6 * k))
        fr = img.crop((off, int((img.height - S) * 0.5), off + S, int((img.height - S) * 0.5) + S))
        fr = Image.fromarray((np.asarray(fr).astype(np.float32) * np.linspace(0.85, 0.25, S)[:, None, None]
                              ).astype(np.uint8))
        d = ImageDraw.Draw(fr)
        y = S - 120 - 90 * math.ceil(len(words) / 3)
        for j in range(0, len(words), 3):
            line = " ".join(words[j:j + 3])
            p = ease((t - 0.4 - 0.35 * (j // 3)) / 0.6)
            if p > 0:
                d.text((70, y + int((1 - p) * 40)), line, font=font,
                       fill=tuple(int(c * p + 20 * (1 - p)) for c in (acc if j == 0 else (245, 245, 250))))
            y += 90
        d.rectangle((70, S - 90, 70 + int(260 * ease((t - 0.2) / 0.8)), S - 82), fill=acc)
        frames.append(fr)
    return frames


def main():
    a = sys.argv[1:]
    secs = float(a[a.index("--seconds") + 1]) if "--seconds" in a else 6.0
    if "--photo" in a:
        photo = a[a.index("--photo") + 1]
        text = a[a.index("--text") + 1]
        accent = a[a.index("--accent") + 1] if "--accent" in a else "green"
        out = a[-1] if not a[-1].startswith("--") and a[-2] not in ("--seconds", "--accent", "--text", "--photo") else None
        encode(photo_frames(photo, text, accent, secs), out)
    else:
        spec = json.load(open(a[0], encoding="utf-8"))
        encode(card_frames(spec, secs), a[1])
    print("ok")


if __name__ == "__main__":
    main()
