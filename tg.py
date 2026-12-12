"""Telegram helper for the Nexus channel agent — Telegram Bot API only (works in the Anthropic cloud, no server).

Env: TG_BOT_TOKEN (never print it) and NEXUS_OWNER_ID (Farhod's Telegram user id). Locally both are also read from
~/.config/metta/nexus_bot.env (lines KEY=value).
The bot is the voice «Claude · Nexus»: it writes to Farhod in DM, posts to the two channels (it is admin there),
and keeps its state as a pinned document in that DM.

Commands (print JSON):
  python tg.py check                     -> bot identity, admin rights in both channels, can it DM Farhod
  python tg.py state-get                 -> state JSON ({} if none)
  python tg.py state-set state.json      -> store state (+ confirms the Telegram updates read by `inbox`)
  python tg.py last-id                   -> highest message id Farhod has sent so far (0 if none)
  python tg.py inbox --after ID          -> Farhod's messages with id > ID + chat_last_id
  python tg.py notify "html text"        -> message to Farhod
  python tg.py preview draft.json        -> header + RU card/caption + UZ card/caption to Farhod
  python tg.py publish draft.json        -> post RU -> @nexus_fergana, UZ -> @nexus_fargona. Refuses unless Farhod
                                            approved AFTER the preview of exactly this draft.
  python tg.py stats                     -> subscriber counts of both channels (for growth tracking)
  python tg.py recent                    -> what this bot has published (the Bot API can't read channel history)
  python tg.py download MSG_ID out_dir   -> save media Farhod sent (photo/document)

draft.json kinds: "photo" (default, card + caption), "text" (text only, up to 4096), "video" (+ "video_file_id" of a video Farhod sent, or "video_file" / "video_ru"+"video_uz" = mp4 you made with motion.py).
A real photo post is kind "photo" with card_ru/card_uz pointing at the downloaded photo files (jpg/png, <10 MB).
draft.json: {"n": 3, "version": 2, "ru": "<b>..</b>", "uz": "...", "card_ru": "card_ru.png", "card_uz": "card_uz.png"}
"""
import hashlib
import json
import mimetypes
import os
import re
import sys
import urllib.error
import urllib.request
import uuid

CH_RU = "@nexus_fergana"
CH_UZ = "@nexus_fargona"
STATE_TAG = "#nexus_state"
CAPTION_LIMIT = 1024
HOME = os.path.expanduser("~")
OFFSET_FILE = os.path.join(HOME, ".nexus_inbox_offset")
GUARD_FILE = os.path.join(HOME, ".nexus_guard.json")
APPROVE_RE = re.compile(
    r"^\s*(да|дa|ок|окей|ok|okay|ha|xa|ха|хо|публикуй|опубликуй|давай|выкладывай|chiqar|joyla|go|yes|👍|✅)(?=$|[\s!.,)👍✅])",
    re.IGNORECASE)


# ---------------------------------------------------------------- low level
def env(name, required=True):
    v = os.environ.get(name)
    if not v:
        p = os.path.expanduser(os.environ.get("NEXUS_BOT_ENV_FILE", "~/.config/metta/nexus_bot.env"))
        if os.path.exists(p):
            for line in open(p):
                if line.startswith(name + "="):
                    v = line.strip().split("=", 1)[1]
    if not v and required:
        sys.exit(f"missing env {name}")
    return v


def token():
    return env("TG_BOT_TOKEN")


# Farhod — the only person whose messages count (his Telegram user id, from env NEXUS_OWNER_ID)
# NEXUS_OWNER_ID may be a comma list: the first id is where we write; messages from any listed id count.
OWNER_IDS = [int(x) for x in (env("NEXUS_OWNER_ID", required=False) or "0").split(",") if x.strip()]
OWNER_ID = OWNER_IDS[0]


def multipart(fields, files):
    b = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for k, (name, data) in files.items():
        ct = mimetypes.guess_type(name)[0] or "application/octet-stream"
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\n'
                     f"Content-Type: {ct}\r\n\r\n".encode() + data + b"\r\n")
    parts.append(f"--{b}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={b}"


def api(method, params=None, files=None, ok_fail=False):
    url = f"https://api.telegram.org/bot{token()}/{method}"
    params = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in (params or {}).items()
              if v is not None}
    if files:
        body, ct = multipart(params, files)
    else:
        body, ct = json.dumps(params).encode(), "application/json"
    req = urllib.request.Request(url, data=body, headers={"Content-Type": ct}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            res = json.load(r)
    except urllib.error.HTTPError as e:
        try:
            res = json.load(e)
        except Exception:
            res = {"ok": False, "description": f"HTTP {e.code}"}
    if not res.get("ok"):
        if ok_fail:
            return None
        sys.exit(f"telegram {method} failed: {res.get('description')}")
    return res["result"]


def download_file(file_id):
    info = api("getFile", {"file_id": file_id})
    url = f"https://api.telegram.org/file/bot{token()}/{info['file_path']}"
    with urllib.request.urlopen(url, timeout=120) as r:
        return info["file_path"], r.read()


def out(x):
    print(json.dumps(x, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- state (pinned document in the DM)
def pinned_state():
    chat = api("getChat", {"chat_id": OWNER_ID}, ok_fail=True)
    if not chat:
        sys.exit("bot cannot reach Farhod: he must open the bot and press Start once")
    pm = chat.get("pinned_message")
    if pm and pm.get("document") and (pm.get("caption") or "").startswith(STATE_TAG):
        return pm
    return None


def state_get():
    pm = pinned_state()
    if not pm:
        return {}
    _, data = download_file(pm["document"]["file_id"])
    return json.loads(data.decode("utf-8"))


def load_guard():
    if os.path.exists(GUARD_FILE):
        return json.load(open(GUARD_FILE))
    return state_get().get("_guard") or {}


def save_guard(g):
    with open(GUARD_FILE, "w") as fh:
        json.dump(g, fh)


def state_set(path):
    st = json.load(open(path, encoding="utf-8"))
    st["_guard"] = load_guard()  # preview/publish bookkeeping travels with the state
    payload = json.dumps(st, ensure_ascii=False, indent=1).encode("utf-8")
    pm = pinned_state()
    done = False
    if pm:
        old = None
        try:
            _, old = download_file(pm["document"]["file_id"])
        except Exception:
            pass
        if old == payload:
            done = True  # nothing changed — no traffic in the chat
        else:
            media = {"type": "document", "media": "attach://f"}
            r = api("editMessageMedia", {"chat_id": OWNER_ID, "message_id": pm["message_id"], "media": media},
                    files={"f": ("nexus_state.json", payload)}, ok_fail=True)
            done = r is not None
    if not done:
        m = api("sendDocument", {"chat_id": OWNER_ID, "caption": f"{STATE_TAG} служебное, не удалять",
                                 "disable_notification": True}, files={"document": ("nexus_state.json", payload)})
        api("pinChatMessage", {"chat_id": OWNER_ID, "message_id": m["message_id"], "disable_notification": True})
        if pm:
            api("deleteMessage", {"chat_id": OWNER_ID, "message_id": pm["message_id"]}, ok_fail=True)
    # confirm the updates that `inbox` has read in this run
    if os.path.exists(OFFSET_FILE):
        off = int(open(OFFSET_FILE).read().strip() or 0)
        if off:
            api("getUpdates", {"offset": off, "limit": 1, "timeout": 0})
        os.remove(OFFSET_FILE)
    out({"saved": True})


# ---------------------------------------------------------------- inbox
def owner_updates():
    ups = api("getUpdates", {"limit": 100, "timeout": 0, "allowed_updates": ["message"]})
    msgs = []
    for u in ups:
        m = u.get("message")
        if m and m.get("chat", {}).get("id") in OWNER_IDS and m.get("from", {}).get("id") == m["chat"]["id"]:
            msgs.append((u["update_id"], m))
    maxu = max([u["update_id"] for u in ups], default=0)
    return msgs, maxu


def cmd_inbox(after):
    msgs, maxu = owner_updates()
    if maxu:
        open(OFFSET_FILE, "w").write(str(maxu + 1))
    res = []
    for _, m in sorted(msgs, key=lambda x: x[1]["message_id"]):
        if m["message_id"] <= after:
            continue
        media = ("photo" if m.get("photo") else "document" if m.get("document") else
                 "voice" if m.get("voice") else "video" if m.get("video") else None)
        fid = ((m.get("video") or {}).get("file_id") or (m["photo"][-1]["file_id"] if m.get("photo") else None)
               or (m.get("document") or {}).get("file_id"))
        res.append({"id": m["message_id"], "date": m["date"], "text": m.get("text") or m.get("caption") or "",
                    "media": media, "file_id": fid, "voice": bool(m.get("voice")),
                    "reply_to": (m.get("reply_to_message") or {}).get("message_id")})
    last = max([r["id"] for r in res], default=after)
    out({"messages": res, "chat_last_id": last})


def cmd_last_id():
    msgs, _ = owner_updates()
    print(max([m["message_id"] for _, m in msgs], default=0))


# ---------------------------------------------------------------- drafts
def draft_hash(d, ru_img, uz_img):
    h = hashlib.sha256()
    for part in (d["ru"], d["uz"], d.get("kind", "photo"), d.get("video_file_id", "")):
        h.update(part.encode())
    h.update(ru_img)
    h.update(uz_img)
    return h.hexdigest()


def load_draft(path):
    d = json.load(open(path, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(path))
    kind = d.get("kind", "photo")  # photo (card + caption) | text (text only) | video (file_id of a video Farhod sent)
    limit = 4096 if kind == "text" else CAPTION_LIMIT
    for k in ("ru", "uz"):
        n = len(re.sub(r"<[^>]+>", "", d[k]))
        if n > limit:
            sys.exit(f"{k} text too long: {n} > {limit} visible chars — shorten it")
    imgs = {"card_ru": b"", "card_uz": b""}
    if kind == "video":
        if d.get("video_file_id"):
            pass
        elif d.get("video_file") or d.get("video_ru"):
            for k, key in (("card_ru", "video_ru"), ("card_uz", "video_uz")):
                p = d.get(key) or d["video_file"]
                p = p if os.path.isabs(p) else os.path.join(base, p)
                imgs[k] = open(p, "rb").read()
        else:
            sys.exit("kind=video needs video_file_id (a video Farhod sent) or video_file / video_ru+video_uz (mp4 path)")
    if kind == "photo":
        for k in ("card_ru", "card_uz"):
            p = d[k] if os.path.isabs(d[k]) else os.path.join(base, d[k])
            imgs[k] = open(p, "rb").read()
    return d, imgs


def send_post(chat, d, key, img, caption):
    kind = d.get("kind", "photo")
    if kind == "text":
        return api("sendMessage", {"chat_id": chat, "text": caption, "parse_mode": "HTML",
                                   "link_preview_options": {"is_disabled": True}})
    if kind == "video":
        if d.get("video_file_id"):
            return api("sendVideo", {"chat_id": chat, "video": d["video_file_id"], "caption": caption,
                                     "parse_mode": "HTML"})
        return api("sendVideo", {"chat_id": chat, "caption": caption, "parse_mode": "HTML",
                                 "supports_streaming": True}, files={"video": ("post.mp4", img)})
    return api("sendPhoto", {"chat_id": chat, "caption": caption, "parse_mode": "HTML"},
               files={"photo": ("card.png", img)})


def cmd_preview(path):
    d, imgs = load_draft(path)
    head = (f"📝 <b>Черновик #{d.get('n', '?')} · версия v{d.get('version', '?')}</b>\n"
            "Ниже RU и UZ — как будет в каналах.\n\n"
            "Ответь сюда:\n"
            "→ правки обычным текстом (что поменять)\n"
            "→ <b>да</b> — публикую в оба канала\n"
            "→ <b>отмена</b> — пропускаем\n"
            "→ <b>верни vN</b> — вернуть версию\n"
            "<i>Отвечаю в течение часа (9:00–22:00).</i>")
    h = api("sendMessage", {"chat_id": OWNER_ID, "text": head, "parse_mode": "HTML"})
    r = send_post(OWNER_ID, d, "ru", imgs["card_ru"], d["ru"])
    u = send_post(OWNER_ID, d, "uz", imgs["card_uz"], d["uz"])
    g = load_guard()
    g.update({"hash": draft_hash(d, imgs["card_ru"], imgs["card_uz"]), "last": u["message_id"], "published": False})
    save_guard(g)
    out({"header": h["message_id"], "ru": r["message_id"], "uz": u["message_id"]})


def verify(res):
    return {"photo": bool(res.get("photo")), "video": bool(res.get("video")),
            "entities": sorted({e["type"] for e in res.get("caption_entities", [])})}


def cmd_publish(path):
    d, imgs = load_draft(path)
    g = load_guard()
    if not g.get("hash"):
        sys.exit("REFUSED: no preview was sent")
    if g.get("published"):
        sys.exit("REFUSED: this preview is already published")
    if g["hash"] != draft_hash(d, imgs["card_ru"], imgs["card_uz"]):
        sys.exit("REFUSED: draft differs from the last preview — send a preview first")
    msgs, _ = owner_updates()
    appr = [m["message_id"] for _, m in msgs if m["message_id"] > g["last"]
            and APPROVE_RE.search(m.get("text") or m.get("caption") or "")]
    if not appr:
        sys.exit("REFUSED: no approval from Farhod after the last preview")
    res = []
    posted = g.get("posted", [])
    for ch, key, text in ((CH_RU, "card_ru", d["ru"]), (CH_UZ, "card_uz", d["uz"])):
        m = send_post(ch, d, key, imgs[key], text)
        link = f"https://t.me/{ch.lstrip('@')}/{m['message_id']}"
        res.append({"channel": ch, "id": m["message_id"], "link": link, **verify(m)})
        posted.append({"channel": ch, "id": m["message_id"], "date": m["date"],
                       "text": re.sub(r"<[^>]+>", "", text)[:80]})
    g.update({"published": True, "approved_by_msg": appr[0], "posted": posted[-20:]})
    save_guard(g)
    out({"published": res})


def cmd_download(mid, out_dir):
    msgs, _ = owner_updates()
    for _, m in msgs:
        if m["message_id"] == mid:
            fid = (m["photo"][-1]["file_id"] if m.get("photo") else
                   (m.get("document") or {}).get("file_id") or (m.get("video") or {}).get("file_id"))
            if fid:
                path, data = download_file(fid)
                os.makedirs(out_dir, exist_ok=True)
                p = os.path.join(out_dir, os.path.basename(path))
                open(p, "wb").write(data)
                print(p)
                return
    sys.exit("no owner media with that id in recent updates")


def cmd_stats():
    """Subscriber counts of both channels (the Bot API gives no views/reactions history)."""
    res = {}
    for ch in (CH_RU, CH_UZ):
        n = api("getChatMemberCount", {"chat_id": ch}, ok_fail=True)
        res[ch] = n
    out(res)


def cmd_check():
    me = api("getMe")
    rep = {"bot": me["username"], "channels": {}}
    for ch in (CH_RU, CH_UZ):
        m = api("getChatMember", {"chat_id": ch, "user_id": me["id"]}, ok_fail=True)
        rep["channels"][ch] = ({"status": m["status"], "can_post": m.get("can_post_messages")} if m
                               else "bot is not in the channel / channel not found")
    rep["can_dm_owner"] = bool(api("getChat", {"chat_id": OWNER_ID}, ok_fail=True))
    out(rep)


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    c = a[0]
    if c == "check":
        cmd_check()
    elif c == "stats":
        cmd_stats()
    elif c == "state-get":
        out(state_get())
    elif c == "state-set":
        state_set(a[1])
    elif c == "last-id":
        cmd_last_id()
    elif c == "inbox":
        cmd_inbox(int(a[a.index("--after") + 1]) if "--after" in a else 0)
    elif c == "notify":
        m = api("sendMessage", {"chat_id": OWNER_ID, "text": a[1][:4000], "parse_mode": "HTML",
                                "link_preview_options": {"is_disabled": True}})
        out({"sent": m["message_id"]})
    elif c == "preview":
        cmd_preview(a[1])
    elif c == "publish":
        cmd_publish(a[1])
    elif c == "recent":
        out(load_guard().get("posted", []))
    elif c == "download":
        cmd_download(int(a[1]), a[2])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
