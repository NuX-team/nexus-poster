# nexus-poster
Cloud Claude agent (scheduled task) that drafts posts for the Nexus Telegram channels, sends previews to Farhod in Telegram
(from the bot «Claude · Nexus»), edits them on his replies and publishes after his «да».

- `CLAUDE.md` — instructions for the agent (rules, flow, style).
- `cards.py` — card generator, `style/` — facts, past posts, example cards.
- `tg.py` — Telegram Bot API client (env `TG_BOT_TOKEN`, `NEXUS_OWNER_ID`). State is a pinned document in the bot's chat with Farhod.
  `publish` refuses without Farhod's approval after the preview of exactly that draft.
Secrets live only in the cloud environment variables, never in this repo.
