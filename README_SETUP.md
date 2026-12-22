# Laptop-OFF Cloud Reel Pipeline Setup (GitHub Actions + Telegram)

This runs **every day at 9:00 AM IST (`03:30 UTC`)** even when your laptop is **completely shut down**, generates a brand-new `50–65s` deep-lore Reel following `REEL_RULES.md`, and sends the **actual `.mp4` video + ready-to-paste caption + account + campaign + upload time** straight to your **Telegram app**!

## 1. Create a Free Telegram Bot (60 seconds)
1. Open Telegram → search **`@BotFather`** → send `/newbot`.
2. Pick any name & username (ending in `bot`). Copy the **`TELEGRAM_BOT_TOKEN`**.
3. Open your new bot's chat and press **Start** (send `hi`).
4. Open this URL in your browser (replace `<TOKEN>` with your token):
   `https://api.telegram.org/bot<TOKEN>/getUpdates`
5. Copy the number in `"chat":{"id":123456789}` — that is your **`TELEGRAM_CHAT_ID`**.

## 2. Upload These Files to `gautamshobhit31/Clipper` (`main` branch)
- `cloud_daily_reel.py`
- `.github/workflows/daily_reel.yml`
- `REEL_RULES.md` (copy from `clipper/REEL_RULES.md`)
- `MASTER_LAUNCH_SCHEDULE.md` (copy from `clipper/MASTER_LAUNCH_SCHEDULE.md`)

## 3. Add 3 GitHub Secrets
Go to **Repo → Settings → Secrets and variables → Actions → New repository secret**:
- `GEMINI_API_KEY`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

## 4. Test Immediately
Go to **Actions → Daily Reel Render & Telegram Alert → Run workflow**!
In ~2–4 minutes, your phone will buzz in Telegram with the rendered `.mp4` + exact account, campaign, IST upload window, and copy-paste caption.
