import discord
from discord import app_commands
from discord.ext import commands
import os
import json
import random
import tempfile

TOKEN = os.getenv("DISCORD_TOKEN") or os.getenv("DISCORD_BOT_TOKEN") or os.getenv("BOT_TOKEN") or os.getenv("TOKEN")
SETTINGS_FILE = "gacha_settings.json"

DEFAULT_SETTINGS = {
    "normal": {"SSR": 3.0, "SR": 7.0, "R": 30.0, "N": 60.0},
    "sr_plus": {"SSR": 30.0, "SR": 70.0},
    "enabled": True,
}

EMOJI = {
    "SSR": "<:SSR_toipe:1585302203722371143>",
    "SR": "<:SR_toipe:1585329692443938866>",
    "R": "<:R_toipe:1584934503921745970>",
    "N": "<:N_toipe:1585329773196869684>",
}

def load_all_settings():
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}

all_settings = load_all_settings()

def get_settings(guild_id: int):
    key = str(guild_id)
    if key not in all_settings:
        all_settings[key] = json.loads(json.dumps(DEFAULT_SETTINGS))
        save_all_settings()
    # Fill missing keys safely if settings file is from an older version.
    current = all_settings[key]
    current.setdefault("normal", dict(DEFAULT_SETTINGS["normal"]))
    current.setdefault("sr_plus", dict(DEFAULT_SETTINGS["sr_plus"]))
    current.setdefault("enabled", True)
    return current

def save_all_settings():
    directory = os.path.dirname(os.path.abspath(SETTINGS_FILE))
    fd, temp_path = tempfile.mkstemp(prefix="gacha_", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(all_settings, f, ensure_ascii=False, indent=2)
        os.replace(temp_path, SETTINGS_FILE)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

def draw(table):
    labels = list(table.keys())
    weights = [float(table[label]) for label in labels]
    return random.choices(labels, weights=weights, k=1)[0]

def result_line(rarity):
    return f"{EMOJI[rarity]} **{rarity}**"

def guild_settings_or_message(interaction: discord.Interaction):
    if interaction.guild_id is None:
        return None
    return get_settings(interaction.guild_id)

async def run_gacha(interaction: discord.Interaction, mode: str, count: int, last_guaranteed: bool = False):
    settings = guild_settings_or_message(interaction)
    if settings is None:
        await interaction.response.send_message("このコマンドはサーバー内で使用してね！", ephemeral=True)
        return
    if not settings.get("enabled", True):
        await interaction.response.send_message("現在、このサーバーのガチャは停止中だよ。", ephemeral=True)
        return

    results = []
    for index in range(count):
        if mode == "sr_plus" or (last_guaranteed and index == count - 1):
            rarity = draw(settings["sr_plus"])
        else:
            rarity = draw(settings["normal"])
        results.append(rarity)

    lines = [f"**{i + 1}回目**：{result_line(r)}" for i, r in enumerate(results)]
    counts = {r: results.count(r) for r in ("SSR", "SR", "R", "N")}
    summary = " / ".join(f"{EMOJI[r]} {counts[r]}" for r in ("SSR", "SR", "R", "N") if counts[r] > 0)
    title = {
        "normal": "ガチャ結果",
        "sr_plus": "SR以上確定ガチャ結果",
    }[mode]
    if last_guaranteed:
        title = "最低保証付き10連ガチャ結果"
    embed = discord.Embed(title=title, description="\n".join(lines), color=discord.Color.magenta())
    embed.add_field(name="排出数", value=summary or "なし", inline=False)
    if last_guaranteed:
        embed.set_footer(text="10回目はSR以上確定！")
    elif mode == "sr_plus":
        embed.set_footer(text="すべてSR以上確定！")
    await interaction.response.send_message(embed=embed)

class ToipeGacha(commands.Bot):
    async def setup_hook(self):
        await self.tree.sync()

intents = discord.Intents.default()
bot = ToipeGacha(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    print(f"ログインしました: {bot.user} (ID: {bot.user.id})")

def admin_only():
    return app_commands.checks.has_permissions(administrator=True)

@bot.tree.command(name="単発", description="通常ガチャを1回引く")
async def normal_single(interaction: discord.Interaction):
    await run_gacha(interaction, "normal", 1)

@bot.tree.command(name="十連", description="通常ガチャを10回引く")
async def normal_ten(interaction: discord.Interaction):
    await run_gacha(interaction, "normal", 10)

@bot.tree.command(name="十連最低保証", description="10回目だけSR以上確定の10連ガチャ")
async def ten_last_guarantee(interaction: discord.Interaction):
    await run_gacha(interaction, "normal", 10, last_guaranteed=True)

@bot.tree.command(name="SR以上単発", description="SSRまたはSRが確定するガチャを1回引く")
async def sr_plus_single(interaction: discord.Interaction):
    await run_gacha(interaction, "sr_plus", 1)

@bot.tree.command(name="SR以上十連", description="10回すべてSSRまたはSR確定のガチャ")
async def sr_plus_ten(interaction: discord.Interaction):
    await run_gacha(interaction, "sr_plus", 10)

def normal_rate_text(settings):
    t = settings["normal"]
    return f"SSR：{t['SSR']:g}% / SR：{t['SR']:g}% / R：{t['R']:g}% / N：{t['N']:g}%"

def sr_rate_text(settings):
    t = settings["sr_plus"]
    return f"SSR：{t['SSR']:g}% / SR：{t['SR']:g}%"

@bot.tree.command(name="排出率", description="現在のガチャ排出率を確認")
async def rates_public(interaction: discord.Interaction):
    settings = guild_settings_or_message(interaction)
    if settings is None:
        await interaction.response.send_message("このコマンドはサーバー内で使用してね！", ephemeral=True)
        return
    status = "稼働中" if settings.get("enabled", True) else "停止中"
    embed = discord.Embed(title="トイペガチャ 排出率", color=discord.Color.gold())
    embed.add_field(name="通常ガチャ", value=normal_rate_text(settings), inline=False)
    embed.add_field(name="SR以上ガチャ・最低保証枠", value=sr_rate_text(settings), inline=False)
    embed.add_field(name="稼働状況", value=status, inline=False)
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="確率確認", description="通常ガチャの確率を確認（管理者専用）")
@admin_only()
async def rates_admin(interaction: discord.Interaction):
    settings = guild_settings_or_message(interaction)
    if settings is None:
        await interaction.response.send_message("サーバー内で使用してね！", ephemeral=True)
        return
    await interaction.response.send_message("現在の通常ガチャ確率：\n" + normal_rate_text(settings), ephemeral=True)

@bot.tree.command(name="確率変更", description="通常ガチャの確率を変更（合計100%・管理者専用）")
@app_commands.describe(ssr="SSRの確率（%）", sr="SRの確率（%）", r="Rの確率（%）", n="Nの確率（%）")
@admin_only()
async def change_normal_rates(
    interaction: discord.Interaction,
    ssr: app_commands.Range[float, 0, 100],
    sr: app_commands.Range[float, 0, 100],
    r: app_commands.Range[float, 0, 100],
    n: app_commands.Range[float, 0, 100],
):
    if interaction.guild_id is None:
        await interaction.response.send_message("サーバー内で使用してね！", ephemeral=True)
        return
    values = {"SSR": ssr, "SR": sr, "R": r, "N": n}
    if abs(sum(values.values()) - 100.0) > 0.001:
        await interaction.response.send_message("確率の合計を100%にしてね。入力された合計：" + f"{sum(values.values()):g}%", ephemeral=True)
        return
    settings = get_settings(interaction.guild_id)
    settings["normal"] = values
    save_all_settings()
    await interaction.response.send_message("通常ガチャの確率を変更したよ！\n" + normal_rate_text(settings), ephemeral=True)

@bot.tree.command(name="SR以上確率変更", description="SR以上ガチャのSSR・SR確率を変更（合計100%・管理者専用）")
@app_commands.describe(ssr="SSRの確率（%）", sr="SRの確率（%）")
@admin_only()
async def change_sr_rates(
    interaction: discord.Interaction,
    ssr: app_commands.Range[float, 0, 100],
    sr: app_commands.Range[float, 0, 100],
):
    if interaction.guild_id is None:
        await interaction.response.send_message("サーバー内で使用してね！", ephemeral=True)
        return
    if abs(ssr + sr - 100.0) > 0.001:
        await interaction.response.send_message(f"SSRとSRの合計を100%にしてね。入力された合計：{ssr + sr:g}%", ephemeral=True)
        return
    settings = get_settings(interaction.guild_id)
    settings["sr_plus"] = {"SSR": ssr, "SR": sr}
    save_all_settings()
    await interaction.response.send_message("SR以上ガチャの確率を変更したよ！\n" + sr_rate_text(settings), ephemeral=True)

@bot.tree.command(name="確率リセット", description="通常・SR以上ガチャの確率を初期値に戻す（管理者専用）")
@admin_only()
async def reset_rates(interaction: discord.Interaction):
    if interaction.guild_id is None:
        await interaction.response.send_message("サーバー内で使用してね！", ephemeral=True)
        return
    settings = get_settings(interaction.guild_id)
    settings["normal"] = dict(DEFAULT_SETTINGS["normal"])
    settings["sr_plus"] = dict(DEFAULT_SETTINGS["sr_plus"])
    save_all_settings()
    await interaction.response.send_message(
        "確率を初期設定に戻したよ！\n通常：" + normal_rate_text(settings) + "\nSR以上：" + sr_rate_text(settings),
        ephemeral=True,
    )

@bot.tree.command(name="ガチャ停止", description="このサーバーのガチャを停止（管理者専用）")
@admin_only()
async def stop_gacha(interaction: discord.Interaction):
    if interaction.guild_id is None:
        await interaction.response.send_message("サーバー内で使用してね！", ephemeral=True)
        return
    settings = get_settings(interaction.guild_id)
    settings["enabled"] = False
    save_all_settings()
    await interaction.response.send_message("このサーバーのガチャを停止したよ。", ephemeral=True)

@bot.tree.command(name="ガチャ再開", description="このサーバーのガチャを再開（管理者専用）")
@admin_only()
async def resume_gacha(interaction: discord.Interaction):
    if interaction.guild_id is None:
        await interaction.response.send_message("サーバー内で使用してね！", ephemeral=True)
        return
    settings = get_settings(interaction.guild_id)
    settings["enabled"] = True
    save_all_settings()
    await interaction.response.send_message("このサーバーのガチャを再開したよ！", ephemeral=True)

@bot.tree.command(name="ガチャ設定確認", description="確率と稼働状況をまとめて確認（管理者専用）")
@admin_only()
async def settings_admin(interaction: discord.Interaction):
    settings = guild_settings_or_message(interaction)
    if settings is None:
        await interaction.response.send_message("サーバー内で使用してね！", ephemeral=True)
        return
    status = "稼働中" if settings.get("enabled", True) else "停止中"
    await interaction.response.send_message(
        f"**通常ガチャ**\n{normal_rate_text(settings)}\n\n"
        f"**SR以上ガチャ・最低保証枠**\n{sr_rate_text(settings)}\n\n"
        f"**稼働状況**\n{status}",
        ephemeral=True,
    )

@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        message = "このコマンドはサーバー管理者だけが使用できるよ！"
    else:
        print(f"コマンドエラー: {error}")
        message = "コマンドの実行中にエラーが発生したよ。時間をおいてもう一度試してね。"
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)

if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN などの環境変数にBotトークンが設定されていません。")
bot.run(TOKEN)
