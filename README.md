# 🎨 `Discord` Just For Fun

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![Discord.py](https://img.shields.io/badge/discord.py-2.7+-blue.svg)](https://github.com/Rapptz/discord.py)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

A Discord bot that turns your text into a row of custom emoji-styled expressions with your choice of font, foreground, and background colors. It sends messages through webhooks under your own name and avatar.

## ✨ Features

- **📝 `/font`** — Type any text (up to admin-defined limit) and pick a font. The bot renders each character as an application emoji and sends them in a continuous row.
- **🎨 Color Support** — Customize text color (`fg`) and background color (`bg`) using names (`red`, `white`, `#FF5733`) via autocomplete.
- **🔤 Font Autocomplete** — Scans your local `Fonts/` folder and suggests available fonts in real time.
- **🪝 Webhook Impersonation** — Messages are sent via webhooks using your nickname and avatar.
- **⚙️ Admin Controls** — `/set_limit`, `/clear`, and `/emoji` commands for server admins.
- **📊 Logging** — Colorful console output with `logging` for easy monitoring.

## 🚀 Deploy on Wispbyte

1. Create a **Python** server on [Wispbyte](https://wispbyte.com).
2. Open the **Startup** tab in the left sidebar.
3. Paste the following into the **Startup Command** field:

   ```bash
   git clone --depth 1 https://github.com/ExploreMaths/Discord-Just-For-Fun.git ./bot
   cd bot
   git fetch --depth 1 origin main
   git reset --hard origin/main
   rm -rf .git
   pip install --upgrade pip
   pip install .
   python main.py
   ```

4. Click **Save Command**.
5. Start the server once and wait for the code to download.
6. Open the **Files** tab in the left sidebar and enter the `bot` directory.
7. Click **Upload Files** and upload your `.env` file.
8. Restart the server.

## ⚠️ Notes

- The bot requires the **Manage Webhooks** permission in your server to send messages under your name.
- Application emojis are limited to **2000** per app. If you run out of slots, use `/clear`.
- Place only vector font files (`.ttf`, `.ttc`, `.otf`, `.woff`, `.woff2`) in the `Fonts/` folder. Bitmap fonts (`.fon`) are ignored.

---

## 📜 License

MIT License — feel free to use, modify, and distribute.
