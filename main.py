import os
import sys
import io
import time
import logging
import discord
from discord import app_commands
from PIL import Image, ImageDraw, ImageFont, ImageColor
from dotenv import load_dotenv

# 启用 Windows ANSI 颜色支持
if os.name == "nt":
    os.system("")


class _ColorFormatter(logging.Formatter):
    """带颜色的日志格式器（ANSI 码不占用对齐宽度）"""
    LEVEL_COLORS = {
        "DEBUG": "\033[36m",      # cyan
        "INFO": "\033[32m",       # green
        "WARNING": "\033[33m",    # yellow
        "ERROR": "\033[31m",      # red
        "CRITICAL": "\033[1;31m", # bold red
    }
    RESET = "\033[0m"
    PREFIX_WIDTH = 22

    def format(self, record):
        color = self.LEVEL_COLORS.get(record.levelname, "")
        time_str = self.formatTime(record, self.datefmt)
        level_str = record.levelname
        prefix_visible = f"{time_str} [{level_str}]"
        prefix = f"{time_str} {color}[{level_str}]{self.RESET}"
        padding = " " * max(0, self.PREFIX_WIDTH - len(prefix_visible))
        return f"{prefix}{padding} {record.getMessage()}"


_handler = logging.StreamHandler(sys.stdout)
_handler.setFormatter(_ColorFormatter(datefmt="%H:%M:%S"))
logger = logging.getLogger("fontbot")
logger.addHandler(_handler)
logger.setLevel(logging.INFO)

load_dotenv()
TOKEN = os.getenv("DISCORD_BOT_TOKEN")

if not TOKEN:
    raise ValueError("DISCORD_BOT_TOKEN not found in .env")

GUILD_ID = os.getenv("GUILD_ID")
SYNC_GUILD = discord.Object(id=int(GUILD_ID)) if GUILD_ID else None

intents = discord.Intents.default()
bot = discord.Client(intents=intents)
tree = app_commands.CommandTree(bot)

# Scanned的字体库：{显示名称: (路径, index)}
FONT_MAP: dict[str, tuple[str, int]] = {}

# 应用表情缓存
_app_emoji_cache: list[discord.Emoji] | None = None
_app_emoji_cache_ts: float = 0.0


def scan_system_fonts():
    """扫描项目根目录下 Fonts 文件夹中的字体（跳过 *.fon 位图字体）"""
    global FONT_MAP
    FONT_MAP = {}

    fonts_dir = os.path.join(os.path.dirname(__file__), "Fonts")
    if not os.path.isdir(fonts_dir):
        os.makedirs(fonts_dir, exist_ok=True)
        logger.warning("Fonts directory not found, auto-created: %s", fonts_dir)
        return

    # 支持的字体格式（排除 *.fon 位图字体）
    exts = {".ttf", ".ttc", ".otf", ".woff", ".woff2"}

    for root, _, files in os.walk(fonts_dir):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext not in exts:
                continue
            path = os.path.join(root, f)

            if ext == ".ttc":
                idx = 0
                while True:
                    try:
                        font = ImageFont.truetype(path, 20, index=idx)
                        family, style = font.getname()
                        name = f"{family} {style}".strip()
                        if name and name not in FONT_MAP:
                            FONT_MAP[name] = (path, idx)
                        idx += 1
                    except Exception:
                        break
            else:
                try:
                    font = ImageFont.truetype(path, 20)
                    family, style = font.getname()
                    name = f"{family} {style}".strip()
                    if name and name not in FONT_MAP:
                        FONT_MAP[name] = (path, 0)
                except Exception:
                    pass


def find_font(user_input: str) -> tuple[str, str, int] | None:
    """Font fuzzy match，返回 (名称, 路径, index)"""
    if not user_input or not FONT_MAP:
        return None

    ui = user_input.lower().strip()

    # 1. 精确匹配
    for name, (path, idx) in FONT_MAP.items():
        if name.lower() == ui:
            return name, path, idx

    # 2. 名称子串匹配
    matches = []
    for name, (path, idx) in FONT_MAP.items():
        if ui in name.lower():
            matches.append((name, path, idx))

    # 3. 文件名匹配
    for name, (path, idx) in FONT_MAP.items():
        filename = os.path.splitext(os.path.basename(path))[0].lower()
        if ui in filename:
            if not any(m[0] == name for m in matches):
                matches.append((name, path, idx))

    if not matches:
        return None

    # 最短名称优先（通常更精确）
    matches.sort(key=lambda x: len(x[0]))
    return matches[0]


def make_font_code(path: str, index: int, font_size: int, fg_hex: str, bg_hex: str) -> str:
    """生成应用表情用的合法代码名（包含字号和颜色信息）"""
    base = os.path.splitext(os.path.basename(path))[0]
    code = "".join(c if c.isalnum() else "_" for c in base)[:5]
    if index > 0:
        code += f"_{index}"
    code += f"_s{font_size}"
    fg_short = fg_hex.lstrip("#")
    bg_short = bg_hex.lstrip("#")
    code += f"_{fg_short}_{bg_short}"
    if len(code) > 24:
        import hashlib
        h = hashlib.md5(code.encode()).hexdigest()[:12]
        code = f"s{font_size}_{h}"
    return code.lower()


def find_unified_font_size(chars: list[str], font_path: str, font_index: int, size: int = 128) -> tuple[int, int, int]:
    """计算所有字统一使用的最大字号，返回 (字号, 最大ascent, 最大descent)"""
    low, high = 1, size * 3
    best_size = 1
    best_ascent = 0
    best_descent = 0

    while low <= high:
        mid = (low + high) // 2
        try:
            font = ImageFont.truetype(font_path, mid, index=font_index)
        except Exception:
            break

        draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        max_width = 0
        min_top = 0
        max_bottom = 0

        for char in chars:
            bbox = draw.textbbox((0, 0), char, font=font)
            max_width = max(max_width, bbox[2] - bbox[0])
            min_top = min(min_top, bbox[1])
            max_bottom = max(max_bottom, bbox[3])

        needed_height = max_bottom - min_top

        if max_width <= size and needed_height <= size:
            best_size = mid
            best_ascent = -min_top
            best_descent = max_bottom
            low = mid + 1
        else:
            high = mid - 1

    return best_size, best_ascent, best_descent


def render_char_to_bytes(char: str, font_path: str, font_index: int, font_size: int, ascent: int, descent: int, fg_color: tuple, bg_color: tuple, size: int = 128):
    """把单个字渲染成 PNG，使用Unified font size、基线对齐和自定义颜色"""
    img = Image.new("RGBA", (size, size), bg_color)
    draw = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype(font_path, font_size, index=font_index)
    except Exception:
        font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), char, font=font)
    w = bbox[2] - bbox[0]

    # 水平居中
    x = (size - w) / 2 - bbox[0]

    # 基线对齐：让所有字的基线在同一水平线上，同时整体垂直居中
    baseline_y = (ascent + size - descent) / 2

    draw.text((x, baseline_y), char, font=font, fill=fg_color)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def get_app_emojis() -> list[discord.Emoji]:
    global _app_emoji_cache, _app_emoji_cache_ts
    now = time.time()
    if _app_emoji_cache is not None and now - _app_emoji_cache_ts < 60:
        return _app_emoji_cache
    _app_emoji_cache = await bot.fetch_application_emojis()
    _app_emoji_cache_ts = now
    return _app_emoji_cache


async def get_or_create_char_emoji(char: str, font_path: str, font_index: int, font_size: int, ascent: int, descent: int, fg_color: tuple, bg_color: tuple, font_code: str) -> discord.Emoji:
    name = f"u{ord(char)}_{font_code}"

    emojis = await get_app_emojis()
    for emoji in emojis:
        if emoji.name == name:
            logger.debug("Reusing application emoji: %s (id=%s)", name, emoji.id)
            return emoji

    image_bytes = render_char_to_bytes(char, font_path, font_index, font_size, ascent, descent, fg_color, bg_color)
    logger.info("Creating new application emoji: %s", name)
    try:
        emoji = await bot.create_application_emoji(name=name, image=image_bytes)
        _app_emoji_cache = None
        logger.info("Application emoji created: %s (id=%s)", name, emoji.id)
        return emoji
    except discord.HTTPException as e:
        if e.code == 50035 or "already exists" in str(e).lower():
            logger.warning("Application emoji race condition: %s", name)
            _app_emoji_cache = None
            emojis = await bot.fetch_application_emojis()
            for emoji in emojis:
                if emoji.name == name:
                    return emoji
        raise


async def get_fontbot_webhook(channel):
    webhooks = await channel.webhooks()
    webhook = discord.utils.get(webhooks, name="FontBot-Webhook")
    if webhook is None:
        webhook = await channel.create_webhook(name="FontBot-Webhook")
        logger.info("Created new webhook: %s", webhook.id)
    else:
        logger.debug("Reusing existing webhook: %s", webhook.id)
    return webhook


# 全局字符限制（0 表示无限制）
char_limit: int = 0

# 颜色预设
COLOR_PRESETS: dict[str, str] = {
    "white": "#FFFFFF",
    "black": "#000000",
    "red": "#FF0000",
    "blue": "#0000FF",
    "green": "#00FF00",
    "yellow": "#FFFF00",
    "purple": "#800080",
    "orange": "#FFA500",
    "pink": "#FFC0CB",
    "gray": "#808080",
    "cyan": "#00FFFF",
    "brown": "#A52A2A",
}


def parse_color(color_str: str) -> tuple[int, int, int, int]:
    """解析颜色字符串为 RGBA，支持名称、十六进制、RGB"""
    color_str = color_str.lower().strip()
    if color_str in COLOR_PRESETS:
        color_str = COLOR_PRESETS[color_str]
    try:
        rgb = ImageColor.getrgb(color_str)
        if len(rgb) == 4:
            return rgb  # type: ignore
        return (*rgb, 255)
    except ValueError as e:
        raise ValueError(f"无法解析颜色: {color_str}") from e


async def color_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    """颜色输入自动补全"""
    current_lower = current.lower()
    matches: list[app_commands.Choice[str]] = []
    for name, hex_val in COLOR_PRESETS.items():
        if current_lower in name or current_lower in hex_val.lower():
            matches.append(app_commands.Choice(name=f"{name} ({hex_val})", value=hex_val))
            if len(matches) >= 25:
                break
    return matches


async def font_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    """字体输入自动补全，最多返回 25 个匹配项"""
    logger.debug("[autocomplete triggered] current='%s' | FONT_MAP size=%d", current, len(FONT_MAP))
    if not FONT_MAP:
        return []
    current_lower = current.lower()
    matches = []
    for name in FONT_MAP:
        if current_lower in name.lower():
            matches.append(app_commands.Choice(name=name, value=name))
    matches.sort(key=lambda c: c.name.lower())
    logger.debug("[autocomplete returning] %d matches", len(matches))
    return matches[:25]


@tree.command(name="set_limit", description="设置 /font 命令的最大字符数（仅管理员）")
@app_commands.describe(limit="最大字符数（0 表示无限制）")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def set_limit_cmd(interaction: discord.Interaction, limit: int):
    is_owner = interaction.user.id == interaction.guild.owner_id
    is_admin = interaction.user.guild_permissions.administrator
    if not is_owner and not is_admin:
        await interaction.response.send_message("你没有权限使用此命令！", ephemeral=True)
        return
    global char_limit
    char_limit = max(0, limit)
    await interaction.response.send_message(f"已设置最大字符数为 **{char_limit}**（0 表示无限制）", ephemeral=True)


@tree.command(name="emoji", description="查看当前应用表情用量")
async def emoji_cmd(interaction: discord.Interaction):
    emojis = await bot.fetch_application_emojis()
    total = len(emojis)
    remaining = 2000 - total
    await interaction.response.send_message(
        f"当前应用表情用量：**{total}** / 2000\n剩余槽位：**{remaining}**",
        ephemeral=True,
    )


@tree.command(name="clear", description="清空所有应用表情（仅管理员）")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def clear_cmd(interaction: discord.Interaction):
    is_owner = interaction.user.id == interaction.guild.owner_id
    is_admin = interaction.user.guild_permissions.administrator
    if not is_owner and not is_admin:
        await interaction.response.send_message("你没有权限使用此命令！", ephemeral=True)
        return

    await interaction.response.defer(thinking=True, ephemeral=True)
    emojis = await bot.fetch_application_emojis()
    deleted = 0
    for emoji in emojis:
        try:
            await emoji.delete()
            deleted += 1
        except Exception as e:
            logger.error("Failed to delete emoji %s: %s", emoji.name, e)

    global _app_emoji_cache
    _app_emoji_cache = None
    logger.info("已清空 %d 个应用表情", deleted)
    await interaction.followup.send(f"已清空 **{deleted}** 个应用表情！", ephemeral=True)


@tree.command(name="font", description="将文字变成一行连续的表情包发送")
@app_commands.describe(
    text="要显示的文字",
    font="选择字体",
    fg="文字颜色，默认 black（支持名称或十六进制如 #FF5733）",
    bg="背景颜色，默认 white（支持名称或十六进制如 #FFFFFF）",
)
@app_commands.autocomplete(font=font_autocomplete)
async def font_cmd(interaction: discord.Interaction, text: str, font: str, fg: str = "black", bg: str = "white"):
    logger.info("Received /font command | user=%s text='%s' font='%s' fg='%s' bg='%s'", interaction.user, text, font, fg, bg)
    await interaction.response.defer(thinking=True, ephemeral=True)

    # 解析颜色
    try:
        fg_color = parse_color(fg)
        bg_color = parse_color(bg)
    except ValueError as e:
        logger.warning("Color parse failed: %s", e)
        await interaction.followup.send(f"Color parse failed：{e}", ephemeral=True)
        return

    chars = [c for c in text if c != " "]
    if not chars:
        logger.warning("Empty text input")
        await interaction.followup.send("至少要输入一个字！", ephemeral=True)
        return

    # 检查字符限制
    if char_limit > 0 and len(chars) > char_limit:
        logger.warning("Text length %d exceeds limit %d", len(chars), char_limit)
        await interaction.followup.send(
            f"文字超出限制！当前最大允许 **{char_limit}** 个字符，请管理员使用 `/set_limit` 调整。",
            ephemeral=True,
        )
        return

    # 优先直接从选择列表命中
    result = FONT_MAP.get(font)
    if result:
        font_name = font
        font_path, font_index = result
        logger.info("Font exact match: %s", font_name)
    else:
        # fallback 模糊匹配
        result = find_font(font)
        if not result:
            logger.warning("Font not found: %s", font)
            await interaction.followup.send(
                f"Font not found：**{font}**。本机已Scanned {len(FONT_MAP)} 个字体，请从选择列表中挑选。",
                ephemeral=True,
            )
            return
        font_name, font_path, font_index = result
        logger.info("Font fuzzy match: %s", font_name)

    # 计算Unified font size（所有字一样大，对齐基线）
    font_size, ascent, descent = find_unified_font_size(chars, font_path, font_index)
    logger.info("Unified font size: %d, ascent=%d, descent=%d", font_size, ascent, descent)

    # 标准化颜色 hex 用于生成 font_code
    fg_hex = f"#{fg_color[0]:02X}{fg_color[1]:02X}{fg_color[2]:02X}"
    bg_hex = f"#{bg_color[0]:02X}{bg_color[1]:02X}{bg_color[2]:02X}"
    font_code = make_font_code(font_path, font_index, font_size, fg_hex, bg_hex)

    # 检查应用表情槽位是否足够
    all_emojis = await bot.fetch_application_emojis()
    needed = 0
    for char in chars:
        name = f"u{ord(char)}_{font_code}"
        if not any(e.name == name for e in all_emojis):
            needed += 1
    remaining = 2000 - len(all_emojis)
    if needed > remaining:
        logger.warning("Not enough emoji slots: need %d, remaining %d", needed, remaining)
        await interaction.followup.send(
            f"应用表情Not enough emoji slots！还需要 **{needed}** 个槽位，但只剩 **{remaining}** 个。\n"
            "请管理员执行 `/clear` 清空后再试。",
            ephemeral=True,
        )
        return

    try:
        webhook = await get_fontbot_webhook(interaction.channel)
    except discord.Forbidden:
        logger.error("Insufficient webhook permissions")
        await interaction.followup.send(
            "我没有权限创建/读取 Webhook，请给我 **管理 Webhook** 权限！",
            ephemeral=True,
        )
        return
    except Exception as e:
        logger.error("Webhook operation failed: %s", e)
        await interaction.followup.send(f"Webhook operation failed：`{e}`", ephemeral=True)
        return

    username = interaction.user.display_name
    avatar_url = interaction.user.display_avatar.url if interaction.user.display_avatar else None

    emoji_parts: list[str] = []
    try:
        for char in chars:
            emoji = await get_or_create_char_emoji(char, font_path, font_index, font_size, ascent, descent, fg_color, bg_color, font_code)
            emoji_parts.append(f"<:{emoji.name}:{emoji.id}>")
    except Exception as e:
        logger.error("Failed to generate/retrieve emoji: %s", e)
        await interaction.followup.send(f"Failed to generate/retrieve emoji：`{e}`", ephemeral=True)
        return

    content = "".join(emoji_parts)
    if len(content) > 2000:
        logger.warning("Message too long: %d characters", len(content))
        await interaction.followup.send("内容太长了，超出 Discord 消息长度限制！", ephemeral=True)
        return

    try:
        await webhook.send(username=username, avatar_url=avatar_url, content=content)
        logger.info("Sent successfully | user=%s chars=%d", username, len(chars))
    except Exception as e:
        logger.error("Send failed: %s", e)
        await interaction.followup.send(f"Send failed：`{e}`", ephemeral=True)
        return

    await interaction.followup.send("已发送！", ephemeral=True)


@bot.event
async def on_ready():
    t0 = time.time()
    scan_system_fonts()
    logger.info("Scanned %d fonts in %.2fs", len(FONT_MAP), time.time() - t0)

    try:
        await tree.sync()
        logger.info("Global commands synced")
    except Exception as e:
        logger.error("Global command sync failed: %s", e)

    if SYNC_GUILD:
        try:
            await tree.sync(guild=SYNC_GUILD)
            logger.info("Guild commands synced (Guild: %s)", GUILD_ID)
        except Exception as e:
            logger.error("Guild command sync failed: %s", e)

    await bot.change_presence(activity=discord.Game(name="Type /font to generate emojis"))
    logger.info("Bot logged in: %s (ID: %s)", bot.user, bot.user.id)


bot.run(TOKEN)
