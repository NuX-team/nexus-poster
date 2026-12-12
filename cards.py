"""Nexus card generator (1280x1280, approved style).

Usage:  python cards.py spec.json out.png
Spec (JSON):
{
  "layout": "headline" | "before_after" | "chat" | "time" | "notifications" | "checklist",
  # time:          {"time":"23:40","lines":["Магазин закрыт.","А вы всё ещё","считаете кассу."]}
  # notifications: {"title":"Учёт ведётся сам.","items":[["Продажа записана","товар ×1 · касса обновлена","сейчас"],...3]}
  # checklist:     {"items":["записать продажи",...4],"punch":["Всё это","делает бот."]}
  "accent": "green" | "yellow" | "blue" | "red" | "purple" | [r,g,b],
  "kicker": "УЧЁТ",                       # small accent line on top
  "footer": "NEXUS · FERGANA",            # optional, default as shown
  # layout=headline
  "headline": [["Сколько",0],["Excel?",1]],   # word + 1 = accent colour
  "motif": "none" | "grid" | "clock" | "terminal" | "frame",
  "frame_word": "Excel?",                 # for motif=frame: word to box (selected-cell)
  "terminal_text": "$ newgen --init",     # for motif=terminal
  # layout=before_after
  "old_label": "Было", "old": "2–3 часа", "new_label": "Стало", "new": "5–10 минут"
  # layout=chat (Farhod chose this style 03.12)
  "bubbles": [["Кто брал iPhone в рассрочку?","right"],["Тетрадь где-то тут…","left"],["Он вроде платил…","left"]],
  "notice_title": "Напоминание о платеже", "notice_sub": "пришло само, вовремя", "punchline": "Бот помнит."
}
"""
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, "fonts", "Montserrat-Var.ttf")
MONO = os.path.join(HERE, "fonts", "DejaVuSansMono-Bold.ttf")
W = H = 1280
BG = (8, 9, 13)
GREY = (120, 126, 145)
ACCENTS = {  # accent, glow
    "green": ((60, 215, 130), (15, 95, 60)),
    "yellow": ((255, 205, 50), (115, 90, 10)),
    "blue": ((90, 160, 255), (40, 70, 150)),
    "red": ((255, 95, 95), (120, 25, 25)),
    "purple": ((175, 120, 255), (70, 35, 140)),
}


def font(size, weight="ExtraBold"):
    f = ImageFont.truetype(FONT, size)
    try:
        f.set_variation_by_name(weight)
    except Exception:
        pass
    return f


def colours(spec):
    a = spec.get("accent", "green")
    if isinstance(a, list):
        acc = tuple(a)
        return acc, tuple(int(c * 0.4) for c in acc)
    return ACCENTS[a]


def base(glow, box=(700, -300, 1500, 500)):
    im = Image.new("RGB", (W, H), BG)
    g = Image.new("RGB", (W, H), (0, 0, 0))
    ImageDraw.Draw(g).ellipse(box, fill=glow)
    g = g.filter(ImageFilter.GaussianBlur(220))
    return Image.composite(g, im, Image.new("L", (W, H), 90))


def wrap(d, words, f, maxw):
    lines, cur, cw = [], [], 0
    sp = d.textlength(" ", font=f)
    for w, h in words:
        l = d.textlength(w, font=f)
        if cur and cw + sp + l > maxw:
            lines.append(cur)
            cur, cw = [], 0
        cw += (sp if cur else 0) + l
        cur.append((w, h))
    lines.append(cur)
    return lines


def headline(im, words, acc, top, bottom, maxw=1100, start=140, gap=26):
    """Draw words auto-fitted into [top, bottom]. Returns word boxes."""
    d = ImageDraw.Draw(im)
    size = start
    while True:
        f = font(size)
        lines = wrap(d, words, f, maxw)
        widest = max(sum(d.textlength(w, font=f) for w, _ in ln) for ln in lines)
        th = len(lines) * (size + 14) + 40
        if (th <= bottom - top and widest <= maxw) or size <= 56:
            break
        size -= 4
    y = top + max(0, (bottom - top - th) // 2)
    sp = d.textlength(" ", font=f)
    boxes = []
    for ln in lines:
        x = 90
        for w, h in ln:
            d.text((x, y), w, font=f, fill=acc if h else (255, 255, 255))
            tw = d.textlength(w, font=f)
            boxes.append((w, x, y, x + tw, y + size))
            x += tw + sp
        y += size + 14
    d.rectangle([90, y + gap, 230, y + gap + 6], fill=acc)
    return boxes, size


def chrome(im, kicker, acc, footer):
    d = ImageDraw.Draw(im)
    if kicker:
        d.text((90, 110), kicker, font=font(38, "Bold"), fill=acc)
    d.text((90, H - 100), footer, font=font(28, "Bold"), fill=GREY)


def motif_grid(im):
    d = ImageDraw.Draw(im, "RGBA")
    for x in range(0, W + 1, 160):
        d.line([x, 900, x, H - 150], fill=(255, 255, 255, 14), width=2)
    for y in range(900, H - 150 + 1, 64):
        d.line([0, y, W, y], fill=(255, 255, 255, 14), width=2)


def motif_clock(im, acc):
    d = ImageDraw.Draw(im, "RGBA")
    cx, cy, R = 1010, 260, 170
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(255, 255, 255, 45), width=4)
    for i in range(12):
        a = math.radians(i * 30 - 90)
        d.line([cx + (R - 8) * math.cos(a), cy + (R - 8) * math.sin(a),
                cx + (R - 30) * math.cos(a), cy + (R - 30) * math.sin(a)],
               fill=(255, 255, 255, 70), width=4)
    d.pieslice([cx - R + 10, cy - R + 10, cx + R - 10, cy + R - 10], start=150, end=210, fill=acc + (95,))
    d.line([cx, cy, cx, cy - 100], fill=(255, 255, 255, 90), width=5)
    d.line([cx, cy, cx + 62, cy + 36], fill=(255, 255, 255, 90), width=5)


def motif_terminal(im, acc, text):
    d = ImageDraw.Draw(im)
    m = ImageFont.truetype(MONO, 36)
    d.text((90, 200), text, font=m, fill=acc)
    cx = 90 + d.textlength(text, font=m) + 10
    d.rectangle([cx, 203, cx + 22, 240], fill=acc)


def motif_frame(im, boxes, word, acc):
    d = ImageDraw.Draw(im, "RGBA")
    for w, x0, y0, x1, y1 in boxes:
        if w == word:
            d.rectangle([x0 - 14, y0 + 10, x1 + 14, y1 + 34], outline=acc + (255,), width=4)
            d.rectangle([x1 + 5, y1 + 25, x1 + 23, y1 + 43], fill=acc + (255,))


def render_headline(spec):
    acc, glow = colours(spec)
    im = base(glow)
    motif = spec.get("motif", "none")
    words = [(w, int(h)) for w, h in spec["headline"]]
    if motif == "grid":
        motif_grid(im)
    if motif == "clock":
        motif_clock(im, acc)
        top = 470
    elif motif == "terminal":
        motif_terminal(im, acc, spec.get("terminal_text", "$ newgen --run"))
        top = 300
    else:
        top = 260
    bottom = 880 if motif == "grid" else H - 170
    boxes, _ = headline(im, words, acc, top, bottom, gap=60 if motif == "frame" else 26)
    if motif == "frame":
        motif_frame(im, boxes, spec.get("frame_word", ""), acc)
    chrome(im, spec.get("kicker", ""), acc, spec.get("footer", "NEXUS · FERGANA"))
    return im


def render_before_after(spec):
    acc, glow = colours(spec)
    im = base(glow, (300, 500, 1500, 1500))
    d = ImageDraw.Draw(im)
    d.text((90, 290), spec.get("old_label", "Было"), font=font(44, "SemiBold"), fill=(130, 134, 150))
    sz = 190
    while d.textlength(spec["old"], font=font(sz)) > W - 200:
        sz -= 6
    f = font(sz)
    d.text((90, 340), spec["old"], font=f, fill=(120, 124, 140))
    b = d.textbbox((90, 340), spec["old"], font=f)
    mid = (b[1] + b[3]) // 2 + 10
    d.line([b[0] - 10, mid, b[2] + 10, mid], fill=(235, 90, 90), width=12)
    d.text((90, 640), spec.get("new_label", "Стало"), font=font(44, "SemiBold"), fill=(170, 174, 190))
    sz = 210
    while d.textlength(spec["new"], font=font(sz)) > W - 180:
        sz -= 6
    d.text((90, 690), spec["new"], font=font(sz), fill=acc)
    chrome(im, spec.get("kicker", ""), acc, spec.get("footer", "NEXUS · FERGANA"))
    return im


def render_chat(spec):
    """Chat bubbles (the pain) + accent notification card (the fix) + punchline.
    spec: bubbles [[text, "right"|"left"], ...] (2-3), notice_title, notice_sub, punchline."""
    acc, glow = colours(spec)
    im = base(glow, (500, -200, 1500, 700))
    d = ImageDraw.Draw(im, "RGBA")
    f = font(46, "SemiBold")
    y = 250
    for i, (text, side) in enumerate(spec["bubbles"][:3]):
        w = d.textlength(text, font=f)
        x0 = W - 90 - w - 60 if side == "right" else 90
        fill = (255, 255, 255, 30) if side == "right" else (255, 255, 255, 18)
        col = (235, 236, 240) if side == "right" else ((170, 174, 190) if i < 2 else (140, 144, 160))
        d.rounded_rectangle([x0, y, x0 + w + 60, y + 100], 34, fill=fill)
        d.text((x0 + 30, y + 25), text, font=f, fill=col)
        y += 120 if side == "right" else 120
    y = max(y + 40, 680)
    d.rounded_rectangle([90, y, W - 90, y + 180], 36, fill=(20, 22, 28, 235), outline=acc + (255,), width=3)
    d.ellipse([130, y + 45, 210, y + 125], fill=acc + (255,))
    d.text((152, y + 55), "!", font=font(54), fill=(20, 20, 20))
    tf = font(48)
    title = spec.get("notice_title", "")
    while d.textlength(title, font=tf) > W - 90 - 240 - 30 and tf.size > 30:
        tf = font(tf.size - 2)
    d.text((240, y + 32), title, font=tf, fill=(255, 255, 255))
    d.text((240, y + 98), spec.get("notice_sub", ""), font=font(38, "SemiBold"), fill=acc)
    pf = font(96)
    pl = spec.get("punchline", "")
    while d.textlength(pl, font=pf) > W - 180 and pf.size > 50:
        pf = font(pf.size - 4)
    d.text((90, y + 250), pl, font=pf, fill=(255, 255, 255))
    chrome(im, spec.get("kicker", ""), acc, spec.get("footer", "NEXUS · FERGANA"))
    return im


def _foot(d, spec):
    d.text((90, H - 100), spec.get("footer", "NEXUS · FERGANA"), font=font(28, "Bold"), fill=GREY)


def _fit(d, text, size, maxw, weight="ExtraBold"):
    f = font(size, weight)
    while d.textlength(text, font=f) > maxw and size > 30:
        size -= 4
        f = font(size, weight)
    return f


def render_time(spec):
    """Huge time + 3 short lines (last one in accent). spec: time, lines[3], kicker."""
    acc, glow = colours(spec)
    im = base(glow, (600, -300, 1500, 600))
    d = ImageDraw.Draw(im)
    d.text((90, 110), spec.get("kicker", ""), font=font(38, "Bold"), fill=acc)
    d.text((80, 230), spec["time"], font=_fit(d, spec["time"], 330, W - 160), fill=(255, 255, 255))
    cols = [(150, 154, 170), (255, 255, 255), acc]
    y = 640
    for i, line in enumerate(spec["lines"][:3]):
        d.text((90, y), line, font=_fit(d, line, 72, W - 180), fill=cols[i])
        y += 90
    _foot(d, spec)
    return im


def render_notifications(spec):
    """Lock-screen style stack. spec: title, items [[title, sub, time], ...] (3), icon_letter, kicker."""
    acc, glow = colours(spec)
    im = base(glow, (200, -300, 1100, 500))
    d = ImageDraw.Draw(im, "RGBA")
    d.text((90, 110), spec.get("kicker", ""), font=font(38, "Bold"), fill=acc)
    d.text((90, 190), spec["title"], font=_fit(d, spec["title"], 92, W - 180), fill=(255, 255, 255))
    y = 400
    for i, (t, sub, tm) in enumerate(spec["items"][:3]):
        a = 235 - i * 40
        d.rounded_rectangle([90, y, W - 90, y + 170], 40, fill=(255, 255, 255, 26 + (2 - i) * 6))
        d.rounded_rectangle([125, y + 40, 205, y + 120], 22, fill=acc + (255,))
        d.text((147, y + 48), spec.get("icon_letter", "N"), font=font(52), fill=(10, 30, 20))
        lf = font(30, "SemiBold")
        tw = d.textlength(tm, font=lf)
        d.text((W - 130 - tw, y + 40), tm, font=lf, fill=(140, 144, 160))
        d.text((235, y + 35), t, font=_fit(d, t, 48, W - 130 - tw - 260), fill=(255, 255, 255, a))
        d.text((235, y + 98), sub, font=_fit(d, sub, 36, W - 360, "SemiBold"), fill=(175, 180, 195, a))
        y += 195
    _foot(d, spec)
    return im


def render_checklist(spec):
    """Ticked & struck routine list + 2-line punchline (2nd line accent). spec: items[4], punch[2], kicker."""
    acc, glow = colours(spec)
    im = base(glow)
    d = ImageDraw.Draw(im)
    d.text((90, 110), spec.get("kicker", ""), font=font(38, "Bold"), fill=acc)
    y = 250
    for t in spec["items"][:4]:
        f = _fit(d, t, 64, W - 280, "Bold")
        d.rounded_rectangle([90, y + 8, 140, y + 58], 10, outline=(130, 134, 150), width=4)
        d.line([102, y + 33, 114, y + 47], fill=acc, width=7)
        d.line([114, y + 47, 132, y + 18], fill=acc, width=7)
        d.text((170, y), t, font=f, fill=(120, 124, 140))
        w = d.textlength(t, font=f)
        d.line([165, y + 40, 175 + w, y + 40], fill=(120, 124, 140), width=6)
        y += 110
    p1, p2 = spec["punch"][:2]
    d.text((90, 760), p1, font=_fit(d, p1, 110, W - 180), fill=(255, 255, 255))
    d.text((90, 880), p2, font=_fit(d, p2, 110, W - 180), fill=acc)
    _foot(d, spec)
    return im


LAYOUTS = {"chat": None, "before_after": None, "time": render_time,
           "notifications": render_notifications, "checklist": render_checklist}


def render_any(spec):
    layout = spec.get("layout", "headline")
    if layout in ("time", "notifications", "checklist"):
        return LAYOUTS[layout](spec)
    if layout == "chat":
        return render_chat(spec)
    if layout == "before_after":
        return render_before_after(spec)
    return render_headline(spec)


def render(spec, out):
    render_any(spec).save(out)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as fh:
        render(json.load(fh), sys.argv[2])
    print("ok", sys.argv[2])
