import discord
from discord.ext import commands
from discord import app_commands
import random
import asyncio
import os
import json
import time

intents = discord.Intents.default()
intents.dm_messages = True
bot = commands.Bot(command_prefix="!", intents=intents)

CHANNEL_ID = 1507056081258549248
ALLOWED_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789._"
BALANCES_FILE = "bot/balances.json"
DAILY_COOLDOWNS_FILE = "bot/daily_cooldowns.json"
SETTINGS_FILE = "bot/settings.json"
WARNINGS_FILE = "bot/warnings.json"

# ── Settings helpers ──────────────────────────────────────────────────────────

def load_settings() -> dict:
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r") as f:
            return json.load(f)
    return {}

def save_settings(data: dict):
    with open(SETTINGS_FILE, "w") as f:
        json.dump(data, f)

# ── Active DM applications state ──────────────────────────────────────────────
# user_id → {"step": int, "answers": list, "guild_id": int}
active_applications: dict[int, dict] = {}

is_scanning = False
allowed_role_id = None

# ── Cooldown helpers ──────────────────────────────────────────────────────────

GAME_COOLDOWN = 60
game_cooldowns: dict[str, float] = {}

def check_cooldown(user_id: int, command: str) -> float:
    key = f"{user_id}:{command}"
    now = time.time()
    last = game_cooldowns.get(key, 0)
    remaining = GAME_COOLDOWN - (now - last)
    return remaining if remaining > 0 else 0

def set_cooldown(user_id: int, command: str):
    game_cooldowns[f"{user_id}:{command}"] = time.time()

# ── Persistence helpers ───────────────────────────────────────────────────────

def load_json(path):
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return {}

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f)

def get_balance(user_id: int) -> int:
    balances = load_json(BALANCES_FILE)
    return balances.get(str(user_id), 500)

def set_balance(user_id: int, amount: int):
    balances = load_json(BALANCES_FILE)
    balances[str(user_id)] = max(0, amount)
    save_json(BALANCES_FILE, balances)

def add_balance(user_id: int, amount: int):
    set_balance(user_id, get_balance(user_id) + amount)

# ── Username scanning helpers ─────────────────────────────────────────────────

def has_allowed_role(interaction: discord.Interaction) -> bool:
    if allowed_role_id is None:
        return True
    return any(role.id == allowed_role_id for role in interaction.user.roles)

def generate_random_username():
    length = random.randint(3, 5)
    return "".join(random.choice(ALLOWED_CHARS) for _ in range(length))

def is_valid_username(username: str) -> bool:
    if len(username) < 3 or len(username) > 5:
        return False
    if ".." in username:
        return False
    if username.startswith('.') or username.endswith('.'):
        return False
    if username.isdigit():
        return False
    return True

# ── Bot events ────────────────────────────────────────────────────────────────

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f"Bot is online | البوت شغال: {bot.user.name}")

# ── Username scanner commands ─────────────────────────────────────────────────

@bot.tree.command(name="only", description="🔒 Set the role allowed to use scanner commands | حدد الرتبة المسموحة")
@app_commands.checks.has_permissions(administrator=True)
async def set_only_role(interaction: discord.Interaction, role: discord.Role):
    global allowed_role_id
    allowed_role_id = role.id
    await interaction.response.send_message(
        f"✅ **Done! | تم!**\n"
        f"Only {role.mention} can use `/start` & `/stop`.\n"
        f"فقط أصحاب رتبة {role.mention} يقدرون يستخدمون `/start` و `/stop`.",
        allowed_mentions=discord.AllowedMentions.none()
    )

@set_only_role.error
async def only_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message(
            "❌ **Admins only! | للأدمن فقط!**", ephemeral=True
        )

@bot.tree.command(name="start", description="▶️ Start scanning for available usernames | ابدأ البحث عن يوزرات")
async def start_scanning(interaction: discord.Interaction):
    global is_scanning
    if not has_allowed_role(interaction):
        await interaction.response.send_message(
            "🚫 **No permission! | ما عندك صلاحية!**", ephemeral=True
        )
        return
    if is_scanning:
        await interaction.response.send_message(
            "⚙️ **Already running! | البوت يعمل بالفعل!**", ephemeral=True
        )
        return
    is_scanning = True
    await interaction.response.send_message("⏳ **Generating... | يجلب اليوزرات...**")
    await scan_loop(interaction.channel)

@bot.tree.command(name="stop", description="⏹️ Stop the username scanner | أوقف البحث")
async def stop_scanning(interaction: discord.Interaction):
    global is_scanning
    if not has_allowed_role(interaction):
        await interaction.response.send_message(
            "🚫 **No permission! | ما عندك صلاحية!**", ephemeral=True
        )
        return
    if not is_scanning:
        await interaction.response.send_message(
            "❌ **Already stopped! | البوت متوقف بالفعل!**", ephemeral=True
        )
        return
    is_scanning = False
    await interaction.response.send_message("🛑 **Stopped! | تم الإيقاف!**")

async def scan_loop(channel):
    global is_scanning
    while is_scanning:
        username = generate_random_username()
        if not is_valid_username(username):
            await channel.send(f"❌ **Invalid | غير صالح** ┃ `{username}`")
            await asyncio.sleep(random.uniform(2.0, 4.0))
            continue
        try:
            await bot.fetch_user_profile(username)
            await channel.send(f"🔴 **Taken | الاسم موجود** ┃ `{username}`")
        except discord.NotFound:
            await channel.send(f"🎯 **Available! | متاح وصيد!** ┃ `{username}`")
        except discord.HTTPException as e:
            if e.status == 429:
                await channel.send("⏸️ **Rate Limited — waiting 2 min | انتظار دقيقتين...**")
                await asyncio.sleep(120)
            else:
                await channel.send(f"❌ **Invalid | غير صالح** ┃ `{username}`")
        await asyncio.sleep(random.uniform(7.0, 13.0))

# ── 💰 Economy & Games ────────────────────────────────────────────────────────

@bot.tree.command(name="balance", description="💰 Check your coin balance | اعرف رصيدك")
async def balance(interaction: discord.Interaction):
    coins = get_balance(interaction.user.id)
    embed = discord.Embed(
        title="💰 Balance | رصيدك",
        description=f"{interaction.user.mention}\n**{coins:,} 🪙**",
        color=discord.Color.gold()
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="daily", description="🎁 Claim your daily coins | احصل على كوينزك اليومية")
async def daily(interaction: discord.Interaction):
    cooldowns = load_json(DAILY_COOLDOWNS_FILE)
    uid = str(interaction.user.id)
    now = time.time()
    last = cooldowns.get(uid, 0)
    remaining = 86400 - (now - last)

    if remaining > 0:
        hours = int(remaining // 3600)
        minutes = int((remaining % 3600) // 60)
        await interaction.response.send_message(
            f"⏳ {interaction.user.mention}\n"
            f"Wait **{hours}h {minutes}m** for your next daily!\n"
            f"انتظر **{hours}س {minutes}د** قبل ما تاخذ يوميتك!",
            ephemeral=True
        )
        return

    reward = random.randint(150, 300)
    cooldowns[uid] = now
    save_json(DAILY_COOLDOWNS_FILE, cooldowns)
    add_balance(interaction.user.id, reward)
    new_bal = get_balance(interaction.user.id)

    embed = discord.Embed(
        title="🎁 Daily Claimed! | يوميتك جاهزة!",
        description=f"{interaction.user.mention}\n"
                    f"You received **+{reward} 🪙** | حصلت على **+{reward} 🪙**\n"
                    f"Balance | رصيدك: **{new_bal:,} 🪙**",
        color=discord.Color.green()
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="gamble", description="🎲 Bet your coins — win or lose! | راهن كوينزك!")
@app_commands.describe(amount="Amount to bet | عدد الكوينز")
async def gamble(interaction: discord.Interaction, amount: int):
    uid = interaction.user.id
    wait = check_cooldown(uid, "gamble")
    if wait:
        await interaction.response.send_message(
            f"⏳ Wait **{int(wait)}s** before playing again!\nانتظر **{int(wait)} ثانية** قبل تلعب!", ephemeral=True
        )
        return
    bal = get_balance(uid)

    if amount <= 0:
        await interaction.response.send_message(
            "❌ Amount must be greater than 0! | المبلغ لازم أكبر من صفر!", ephemeral=True
        )
        return
    if amount > bal:
        await interaction.response.send_message(
            f"❌ Not enough coins! | ما عندك كوينز كافية!\nBalance | رصيدك: **{bal:,} 🪙**", ephemeral=True
        )
        return

    set_cooldown(uid, "gamble")
    win = random.random() < 0.5
    if win:
        add_balance(uid, amount)
        new_bal = get_balance(uid)
        embed = discord.Embed(
            title="🎲 You Won! | فزت! 🎉",
            description=f"{interaction.user.mention}\n"
                        f"You won **+{amount:,} 🪙** | ربحت **+{amount:,} 🪙**\n"
                        f"Balance | رصيدك: **{new_bal:,} 🪙**",
            color=discord.Color.green()
        )
    else:
        add_balance(uid, -amount)
        new_bal = get_balance(uid)
        embed = discord.Embed(
            title="🎲 You Lost! | خسرت! 💸",
            description=f"{interaction.user.mention}\n"
                        f"You lost **-{amount:,} 🪙** | خسرت **-{amount:,} 🪙**\n"
                        f"Balance | رصيدك: **{new_bal:,} 🪙**",
            color=discord.Color.red()
        )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="coinflip", description="🪙 Flip a coin — heads or tails? | تور أو كتابة؟")
@app_commands.describe(choice="Pick heads or tails | اختر", amount="Amount to bet | عدد الكوينز")
@app_commands.choices(choice=[
    app_commands.Choice(name="🦅 Heads | تور", value="heads"),
    app_commands.Choice(name="✍️ Tails | كتابة", value="tails"),
])
async def coinflip(interaction: discord.Interaction, choice: str, amount: int):
    uid = interaction.user.id
    wait = check_cooldown(uid, "coinflip")
    if wait:
        await interaction.response.send_message(
            f"⏳ Wait **{int(wait)}s** before playing again!\nانتظر **{int(wait)} ثانية** قبل تلعب!", ephemeral=True
        )
        return
    bal = get_balance(uid)

    if amount <= 0:
        await interaction.response.send_message(
            "❌ Amount must be greater than 0! | المبلغ لازم أكبر من صفر!", ephemeral=True
        )
        return
    if amount > bal:
        await interaction.response.send_message(
            f"❌ Not enough coins! | ما عندك كوينز كافية!\nBalance | رصيدك: **{bal:,} 🪙**", ephemeral=True
        )
        return

    set_cooldown(uid, "coinflip")
    result = random.choice(["heads", "tails"])
    result_emoji = "🦅" if result == "heads" else "✍️"
    result_label = "Heads | تور" if result == "heads" else "Tails | كتابة"

    if result == choice:
        add_balance(uid, amount)
        new_bal = get_balance(uid)
        embed = discord.Embed(
            title=f"🪙 {result_emoji} {result_label}",
            description=f"{interaction.user.mention} **Correct! | خمّنت صح!**\n"
                        f"You won **+{amount:,} 🪙** | ربحت **+{amount:,} 🪙**\n"
                        f"Balance | رصيدك: **{new_bal:,} 🪙**",
            color=discord.Color.green()
        )
    else:
        add_balance(uid, -amount)
        new_bal = get_balance(uid)
        embed = discord.Embed(
            title=f"🪙 {result_emoji} {result_label}",
            description=f"{interaction.user.mention} **Wrong! | خمّنت غلط!**\n"
                        f"You lost **-{amount:,} 🪙** | خسرت **-{amount:,} 🪙**\n"
                        f"Balance | رصيدك: **{new_bal:,} 🪙**",
            color=discord.Color.red()
        )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="slots", description="🎰 Spin the slot machine! | العب على الماكينة!")
@app_commands.describe(amount="Amount to bet | عدد الكوينز")
async def slots(interaction: discord.Interaction, amount: int):
    uid = interaction.user.id
    wait = check_cooldown(uid, "slots")
    if wait:
        await interaction.response.send_message(
            f"⏳ Wait **{int(wait)}s** before playing again!\nانتظر **{int(wait)} ثانية** قبل تلعب!", ephemeral=True
        )
        return
    bal = get_balance(uid)

    if amount <= 0:
        await interaction.response.send_message(
            "❌ Amount must be greater than 0! | المبلغ لازم أكبر من صفر!", ephemeral=True
        )
        return
    if amount > bal:
        await interaction.response.send_message(
            f"❌ Not enough coins! | ما عندك كوينز كافية!\nBalance | رصيدك: **{bal:,} 🪙**", ephemeral=True
        )
        return

    set_cooldown(uid, "slots")
    SYMBOLS = ["🍒", "🍋", "🍊", "⭐", "💎", "7️⃣"]
    WEIGHTS  = [30,   25,   20,   15,   7,    3]

    reels   = random.choices(SYMBOLS, weights=WEIGHTS, k=3)
    display = " | ".join(reels)

    if reels[0] == reels[1] == reels[2]:
        if reels[0] == "7️⃣":
            mult  = 10
            title = "🎰 JACKPOT!! 777! | جاك بوت!! 🎉"
            color = discord.Color.gold()
        elif reels[0] == "💎":
            mult  = 6
            title = "💎 Triple Diamonds! | ثلاث ألماسات! 🤑"
            color = discord.Color.blue()
        else:
            mult  = 3
            title = "✨ Triple Match! | ثلاثة متطابقة!"
            color = discord.Color.green()
        winnings = amount * mult
        add_balance(uid, winnings - amount)
        new_bal = get_balance(uid)
        embed = discord.Embed(
            title=title,
            description=f"**[ {display} ]**\n\n"
                        f"{interaction.user.mention}\n"
                        f"You won **+{winnings - amount:,} 🪙** (x{mult}) | ربحت **+{winnings - amount:,} 🪙**\n"
                        f"Balance | رصيدك: **{new_bal:,} 🪙**",
            color=color
        )
    elif reels[0] == reels[1] or reels[1] == reels[2] or reels[0] == reels[2]:
        winnings = int(amount * 0.5)
        add_balance(uid, -winnings)
        new_bal = get_balance(uid)
        embed = discord.Embed(
            title="🎰 Close! | قريب!",
            description=f"**[ {display} ]**\n\n"
                        f"{interaction.user.mention}\n"
                        f"Lost half the bet **-{winnings:,} 🪙** | خسرت نص الرهان\n"
                        f"Balance | رصيدك: **{new_bal:,} 🪙**",
            color=discord.Color.orange()
        )
    else:
        add_balance(uid, -amount)
        new_bal = get_balance(uid)
        embed = discord.Embed(
            title="🎰 No Win! | ما فزت!",
            description=f"**[ {display} ]**\n\n"
                        f"{interaction.user.mention}\n"
                        f"You lost **-{amount:,} 🪙** | خسرت **-{amount:,} 🪙**\n"
                        f"Balance | رصيدك: **{new_bal:,} 🪙**",
            color=discord.Color.red()
        )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="leaderboard", description="🏆 Top richest players | أغنى اللاعبين")
async def leaderboard(interaction: discord.Interaction):
    balances = load_json(BALANCES_FILE)
    if not balances:
        await interaction.response.send_message(
            "📭 No players yet! | ما في لاعبين بعد!", ephemeral=True
        )
        return

    sorted_bal = sorted(balances.items(), key=lambda x: x[1], reverse=True)[:10]
    medals = ["🥇", "🥈", "🥉"] + ["🏅"] * 7
    lines = []
    for i, (uid, coins) in enumerate(sorted_bal):
        try:
            user = await bot.fetch_user(int(uid))
            name = user.display_name
        except Exception:
            name = f"User #{uid[-4:]}"
        lines.append(f"{medals[i]} **{name}** — {coins:,} 🪙")

    embed = discord.Embed(
        title="🏆 Leaderboard | لوحة الصدارة",
        description="\n".join(lines),
        color=discord.Color.gold()
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="reset", description="🔄 Reset a player's balance & cooldowns (Admin) | ريست لاعب أو الكل")
@app_commands.describe(member="Player to reset | اللاعب — leave empty to reset all | فاضي = ريست الكل")
@app_commands.checks.has_permissions(administrator=True)
async def reset_cmd(interaction: discord.Interaction, member: discord.Member = None):
    balances      = load_json(BALANCES_FILE)
    cooldowns_data = load_json(DAILY_COOLDOWNS_FILE)

    if member:
        uid = str(member.id)
        balances[uid] = 500
        cooldowns_data.pop(uid, None)
        keys_to_remove = [k for k in game_cooldowns if k.startswith(f"{member.id}:")]
        for k in keys_to_remove:
            del game_cooldowns[k]
        save_json(BALANCES_FILE, balances)
        save_json(DAILY_COOLDOWNS_FILE, cooldowns_data)
        embed = discord.Embed(
            title="🔄 Reset Done! | تم الريست!",
            description=f"✅ {member.mention}\n"
                        f"Balance reset to **500 🪙** | رصيده رجع **500 🪙**\n"
                        f"All cooldowns cleared | كل الكولداونات مسحت",
            color=discord.Color.orange()
        )
        await interaction.response.send_message(embed=embed)
    else:
        for uid in balances:
            balances[uid] = 500
        cooldowns_data.clear()
        game_cooldowns.clear()
        save_json(BALANCES_FILE, balances)
        save_json(DAILY_COOLDOWNS_FILE, cooldowns_data)
        embed = discord.Embed(
            title="🔄 Full Reset! | ريست الكل!",
            description=f"✅ **{len(balances)} players** reset to **500 🪙** each\n"
                        f"تم ريست **{len(balances)} لاعب** إلى **500 🪙**\n"
                        f"All cooldowns cleared | كل الكولداونات مسحت للجميع",
            color=discord.Color.orange()
        )
        await interaction.response.send_message(embed=embed)

@reset_cmd.error
async def reset_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message(
            "❌ **Admins only! | للأدمن فقط!**", ephemeral=True
        )

@bot.tree.command(name="give", description="💸 Give or remove coins from a player (Admin) | أعطِ أو اسحب كوينز من لاعب")
@app_commands.describe(
    member="Player to give/remove coins from | اللاعب",
    amount="Positive to add, negative to remove | موجب لإضافة، سالب لسحب"
)
@app_commands.checks.has_permissions(administrator=True)
async def give_cmd(interaction: discord.Interaction, member: discord.Member, amount: int):
    if amount == 0:
        await interaction.response.send_message(
            "❌ Amount can't be zero! | المبلغ ما يكون صفر!", ephemeral=True
        )
        return

    old_bal = get_balance(member.id)
    add_balance(member.id, amount)
    new_bal = get_balance(member.id)

    if amount > 0:
        embed = discord.Embed(
            title="💸 Coins Added! | تمت الإضافة!",
            description=f"{interaction.user.mention} → {member.mention}\n"
                        f"Added **+{amount:,} 🪙** | أضاف **+{amount:,} 🪙**\n\n"
                        f"Before | قبل: **{old_bal:,} 🪙**\n"
                        f"After | بعد: **{new_bal:,} 🪙**",
            color=discord.Color.green()
        )
    else:
        embed = discord.Embed(
            title="💸 Coins Removed! | تم السحب!",
            description=f"{interaction.user.mention} → {member.mention}\n"
                        f"Removed **{amount:,} 🪙** | سحب **{abs(amount):,} 🪙**\n\n"
                        f"Before | قبل: **{old_bal:,} 🪙**\n"
                        f"After | بعد: **{new_bal:,} 🪙**",
            color=discord.Color.orange()
        )
    await interaction.response.send_message(embed=embed)

@give_cmd.error
async def give_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message(
            "❌ **Admins only! | للأدمن فقط!**", ephemeral=True
        )

ROB_COOLDOWN = 1800  # 30 minutes

def check_rob_cooldown(user_id: int) -> float:
    key = f"{user_id}:rob"
    now = time.time()
    last = game_cooldowns.get(key, 0)
    remaining = ROB_COOLDOWN - (now - last)
    return remaining if remaining > 0 else 0

@bot.tree.command(name="rob", description="🦹 Rob coins from another player! | اسرق كوينز من لاعب آخر!")
@app_commands.describe(member="Player to rob | اللاعب اللي تبي تسرقه")
async def rob_cmd(interaction: discord.Interaction, member: discord.Member):
    robber_id = interaction.user.id
    victim_id = member.id

    if member.bot:
        await interaction.response.send_message(
            "❌ You can't rob a bot! | ما تقدر تسرق بوت!", ephemeral=True
        )
        return

    if robber_id == victim_id:
        await interaction.response.send_message(
            "❌ You can't rob yourself! | ما تقدر تسرق نفسك!", ephemeral=True
        )
        return

    wait = check_rob_cooldown(robber_id)
    if wait:
        mins = int(wait // 60)
        secs = int(wait % 60)
        await interaction.response.send_message(
            f"⏳ You need to lay low for **{mins}m {secs}s** before robbing again!\n"
            f"انتظر **{mins} دقيقة {secs} ثانية** قبل ما تسرق مرة ثانية!",
            ephemeral=True
        )
        return

    victim_bal = get_balance(victim_id)
    if victim_bal < 100:
        await interaction.response.send_message(
            f"💸 {member.mention} is too broke to rob! | ما عنده كوينز تكفي للسرقة!\n"
            f"Their balance | رصيده: **{victim_bal:,} 🪙**",
            ephemeral=True
        )
        return

    set_cooldown(robber_id, "rob")

    success_chance = 0.55
    stolen = random.randint(400, 500)
    stolen = min(stolen, victim_bal)

    if random.random() < success_chance:
        add_balance(victim_id, -stolen)
        add_balance(robber_id, stolen)
        robber_bal = get_balance(robber_id)
        victim_new_bal = get_balance(victim_id)
        embed = discord.Embed(
            title="🦹 Robbery Successful! | السرقة نجحت!",
            description=f"🎉 {interaction.user.mention} robbed {member.mention}!\n"
                        f"سرق **{stolen:,} 🪙** من {member.mention}!\n\n"
                        f"💰 Your balance | رصيدك: **{robber_bal:,} 🪙** (+{stolen:,})\n"
                        f"😢 Victim balance | رصيد الضحية: **{victim_new_bal:,} 🪙** (-{stolen:,})",
            color=discord.Color.green()
        )
        embed.set_footer(text="🕐 30 min cooldown | كولداون 30 دقيقة")
    else:
        fine = random.randint(200, 350)
        fine = min(fine, get_balance(robber_id))
        add_balance(robber_id, -fine)
        robber_bal = get_balance(robber_id)
        embed = discord.Embed(
            title="🚔 Caught! | اتمسك!",
            description=f"😂 {interaction.user.mention} tried to rob {member.mention} and got caught!\n"
                        f"حاول يسرق وانمسك! دفع غرامة!\n\n"
                        f"💸 Fine paid | الغرامة: **{fine:,} 🪙**\n"
                        f"💰 Your balance | رصيدك: **{robber_bal:,} 🪙**",
            color=discord.Color.red()
        )
        embed.set_footer(text="🕐 30 min cooldown | كولداون 30 دقيقة")

    await interaction.response.send_message(embed=embed)

# ── 🚩 Flag Guessing Game ─────────────────────────────────────────────────────

# FLAGS: (emoji, display_label, [accepted_answers])
FLAGS = [
    ("🇸🇦", "السعودية | Saudi Arabia",    ["السعودية", "المملكة العربية السعودية", "saudi arabia", "saudi"]),
    ("🇦🇪", "الإمارات | UAE",              ["الامارات", "الإمارات", "الامارات العربية", "uae", "emirates"]),
    ("🇰🇼", "الكويت | Kuwait",             ["الكويت", "kuwait"]),
    ("🇶🇦", "قطر | Qatar",                 ["قطر", "qatar"]),
    ("🇧🇭", "البحرين | Bahrain",           ["البحرين", "bahrain"]),
    ("🇴🇲", "عمان | Oman",                 ["عمان", "oman"]),
    ("🇾🇪", "اليمن | Yemen",               ["اليمن", "yemen"]),
    ("🇮🇶", "العراق | Iraq",               ["العراق", "iraq"]),
    ("🇸🇾", "سوريا | Syria",               ["سوريا", "syria"]),
    ("🇱🇧", "لبنان | Lebanon",             ["لبنان", "lebanon"]),
    ("🇯🇴", "الأردن | Jordan",             ["الأردن", "الاردن", "jordan"]),
    ("🇵🇸", "فلسطين | Palestine",          ["فلسطين", "palestine"]),
    ("🇪🇬", "مصر | Egypt",                 ["مصر", "egypt"]),
    ("🇱🇾", "ليبيا | Libya",               ["ليبيا", "libya"]),
    ("🇹🇳", "تونس | Tunisia",              ["تونس", "tunisia"]),
    ("🇩🇿", "الجزائر | Algeria",           ["الجزائر", "algeria"]),
    ("🇲🇦", "المغرب | Morocco",            ["المغرب", "morocco"]),
    ("🇸🇩", "السودان | Sudan",             ["السودان", "sudan"]),
    ("🇸🇴", "الصومال | Somalia",           ["الصومال", "somalia"]),
    ("🇹🇷", "تركيا | Turkey",              ["تركيا", "turkey", "türkiye"]),
    ("🇮🇷", "إيران | Iran",                ["ايران", "إيران", "iran"]),
    ("🇵🇰", "باكستان | Pakistan",          ["باكستان", "pakistan"]),
    ("🇮🇳", "الهند | India",               ["الهند", "india"]),
    ("🇨🇳", "الصين | China",               ["الصين", "china"]),
    ("🇯🇵", "اليابان | Japan",             ["اليابان", "japan"]),
    ("🇰🇷", "كوريا الجنوبية | South Korea", ["كوريا الجنوبية", "south korea", "korea"]),
    ("🇺🇸", "أمريكا | USA",               ["امريكا", "أمريكا", "الولايات المتحدة", "usa", "united states", "america"]),
    ("🇬🇧", "بريطانيا | UK",              ["بريطانيا", "المملكة المتحدة", "england", "uk", "britain"]),
    ("🇫🇷", "فرنسا | France",              ["فرنسا", "france"]),
    ("🇩🇪", "ألمانيا | Germany",           ["المانيا", "ألمانيا", "germany"]),
    ("🇮🇹", "إيطاليا | Italy",             ["ايطاليا", "إيطاليا", "italy"]),
    ("🇪🇸", "إسبانيا | Spain",             ["اسبانيا", "إسبانيا", "spain"]),
    ("🇧🇷", "البرازيل | Brazil",           ["البرازيل", "brazil"]),
    ("🇦🇷", "الأرجنتين | Argentina",       ["الأرجنتين", "argentina"]),
    ("🇷🇺", "روسيا | Russia",              ["روسيا", "russia"]),
    ("🇨🇦", "كندا | Canada",               ["كندا", "canada"]),
    ("🇦🇺", "أستراليا | Australia",        ["استراليا", "أستراليا", "australia"]),
    ("🇲🇽", "المكسيك | Mexico",            ["المكسيك", "mexico"]),
    ("🇳🇱", "هولندا | Netherlands",        ["هولندا", "netherlands", "holland"]),
    ("🇵🇹", "البرتغال | Portugal",         ["البرتغال", "portugal"]),
    ("🇸🇪", "السويد | Sweden",             ["السويد", "sweden"]),
    ("🇳🇴", "النرويج | Norway",            ["النرويج", "norway"]),
    ("🇨🇭", "سويسرا | Switzerland",        ["سويسرا", "switzerland"]),
    ("🇬🇷", "اليونان | Greece",            ["اليونان", "greece"]),
    ("🇵🇱", "بولندا | Poland",             ["بولندا", "poland"]),
    ("🇮🇩", "إندونيسيا | Indonesia",       ["اندونيسيا", "إندونيسيا", "indonesia"]),
    ("🇹🇭", "تايلاند | Thailand",          ["تايلاند", "thailand"]),
    ("🇲🇾", "ماليزيا | Malaysia",          ["ماليزيا", "malaysia"]),
    ("🇳🇬", "نيجيريا | Nigeria",           ["نيجيريا", "nigeria"]),
    ("🇿🇦", "جنوب أفريقيا | South Africa", ["جنوب افريقيا", "جنوب أفريقيا", "south africa"]),
]

active_flag_games = set()

@bot.tree.command(name="flag", description="🚩 Guess the country from its flag! | خمّن الدولة من علمها!")
async def flag_game(interaction: discord.Interaction):
    wait = check_cooldown(interaction.user.id, "flag")
    if wait:
        await interaction.response.send_message(
            f"⏳ Wait **{int(wait)}s** before starting a new game!\nانتظر **{int(wait)} ثانية** قبل لعبة جديدة!", ephemeral=True
        )
        return
    cid = interaction.channel_id
    if cid in active_flag_games:
        await interaction.response.send_message(
            "⚠️ A game is already running here! | في لعبة شغالة بالفعل!", ephemeral=True
        )
        return

    set_cooldown(interaction.user.id, "flag")
    active_flag_games.add(cid)

    correct_flag, correct_label, correct_answers = random.choice(FLAGS)
    correct_name = correct_label
    reward = random.randint(50, 150)

    wrong_options = [f[1] for f in FLAGS if f[0] != correct_flag]
    wrong_choices = random.sample(wrong_options, 3)
    all_choices   = wrong_choices + [correct_name]
    random.shuffle(all_choices)

    game_won = {"value": False}

    class FlagView(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=30)
            for choice in all_choices:
                btn = discord.ui.Button(label=choice, style=discord.ButtonStyle.primary)
                btn.callback = self.make_callback(choice)
                self.add_item(btn)

        def disable_all(self):
            for child in self.children:
                child.disabled = True

        def make_callback(self, choice):
            async def callback(btn_interaction: discord.Interaction):
                if game_won["value"]:
                    await btn_interaction.response.send_message(
                        "🏁 Game over! Someone won already.\nاللعبة انتهت! في شخص فاز قبلك.", ephemeral=True
                    )
                    return
                if choice == correct_name:
                    game_won["value"] = True
                    self.stop()
                    self.disable_all()
                    active_flag_games.discard(cid)
                    add_balance(btn_interaction.user.id, reward)
                    new_bal = get_balance(btn_interaction.user.id)
                    win_embed = discord.Embed(
                        title="✅ Winner! | فاز شخص!",
                        description=f"🎉 {btn_interaction.user.mention} got it first!\nكان الأول وخمّن صح!\n\n"
                                    f"Answer | الجواب: **{correct_name}** {correct_flag}\n"
                                    f"Won **+{reward} 🪙** | ربح **+{reward} 🪙**\n"
                                    f"Balance | رصيده: **{new_bal:,} 🪙**",
                        color=discord.Color.green()
                    )
                    await btn_interaction.response.edit_message(embed=win_embed, view=self)
                else:
                    await btn_interaction.response.send_message(
                        "❌ Wrong! Try next time! | غلطت! جرّب المرة الجاية 😅", ephemeral=True
                    )
            return callback

        async def on_timeout(self):
            if not game_won["value"]:
                active_flag_games.discard(cid)
                self.disable_all()
                timeout_embed = discord.Embed(
                    title="⏰ Time's Up! | انتهى الوقت!",
                    description=f"Nobody guessed right! | ما في أحد خمّن صح!\n"
                                f"Answer | الجواب: **{correct_name}** {correct_flag}",
                    color=discord.Color.red()
                )
                try:
                    await interaction.edit_original_response(embed=timeout_embed, view=self)
                except Exception:
                    pass

    embed = discord.Embed(
        title="🚩 Guess the Country! | خمّن الدولة!",
        description=f"# {correct_flag}\n\n"
                    f"Press the correct country name to win **{reward} 🪙**!\n"
                    f"اضغط على اسم الدولة الصحيحة واربح **{reward} 🪙**!\n"
                    f"⏳ **30 seconds | ثانية**",
        color=discord.Color.blue()
    )
    view = FlagView()
    await interaction.response.send_message(embed=embed, view=view)
    active_flag_games.discard(cid)

# ── ❓ Random Questions Game ───────────────────────────────────────────────────

QUESTIONS = [
    "🚿 When did you last shower? | متى آخر مرة تحممت؟",
    "😴 How many hours did you sleep today? | كم ساعة نمت اليوم؟",
    "🍕 What was the last thing you ate? | آخر أكلة أكلتها إيش كانت؟",
    "📱 How many hours a day on your phone? | كم ساعة تقضي على جوالك يومياً؟",
    "😬 When did you last brush your teeth? | متى آخر مرة نظّفت أسنانك؟",
    "😳 What's your most embarrassing moment? | أحرج موقف صارلك؟",
    "🤥 What's the last lie you told? | آخر كذبة كذبتها إيش كانت؟",
    "💸 What's the last thing you bought? | آخر شيء اشتريته؟",
    "🎮 What's the last game you played? | آخر لعبة لعبتها؟",
    "📺 Last show or movie you watched? | آخر مسلسل أو فيلم شفته؟",
    "😡 What was the last thing that annoyed you? | آخر شيء زعّلك؟",
    "🤩 What's your favorite thing to do? | أكثر شيء تحب تسوّيه؟",
    "😂 What's the last thing that made you laugh? | آخر شيء ضحّكك؟",
    "🏃 When did you last exercise? | متى آخر مرة رضت؟",
    "🌙 What time do you usually sleep? | متى تنام عادةً؟",
    "☀️ What time do you usually wake up? | متى تصحى عادةً؟",
    "🍦 What's your favorite ice cream flavor? | إيش مزّة آيسكريم المفضّلة عندك؟",
    "🐾 Do you have any pets? | عندك حيوانات أليفة؟",
    "🤫 What's your biggest secret? | أكثر سر تخاف يطلع عنك؟",
    "🎵 Last song you listened to? | آخر أغنية سمعتها؟",
    "📚 Last book you read? | آخر كتاب قرأته؟",
    "✈️ Last country you visited? | آخر بلد سافرت فيه؟",
    "💭 What are you thinking about right now? | إيش تفكر فيه هالحين؟",
    "🌮 What's your favorite food? | إيش أكلتك المفضّلة؟",
    "😎 What are you most proud of about yourself? | إيش أكثر شيء تفتخر فيه في نفسك؟",
    "👀 Last thing you googled? | آخر شيء بحثت عنه على قوقل؟",
    "🎯 What's your goal this year? | إيش هدفك هذي السنة؟",
    "🧠 Strangest thing you thought about this week? | إيش أغرب شيء فكّرت فيه هالأسبوع؟",
    "💤 What do you dream about most? | أكثر حلم تحلم فيه؟",
    "🏠 Where would you live if you could choose? | وين تبي تسكن لو قدرت تختار؟",
    "⏰ If you could go back in time, where would you go? | لو رجعت بالوقت وين كنت ترجع؟",
    "🦸 If you had a superpower, what would you pick? | لو عندك قوة خارقة إيش تختار؟",
    "🎂 How old are you? We won't judge 😏 | قديش عمرك؟ ما راح نحكم 😏",
    "🥶 What's your biggest fear? | إيش أكثر شيء تخاف منه؟",
    "😍 Best thing that happened to you this week? | إيش أحلى شيء صارلك هالأسبوع؟",
    "🧹 When did you last clean your room? | متى آخر مرة ذبحت غرفتك؟",
    "🌟 If you could learn anything instantly, what would you pick? | لو تقدر تتعلم أي شيء فوراً إيش تختار؟",
]

@bot.tree.command(name="question", description="❓ Random question for everyone! | سؤال عشوائي للجميع!")
async def question_game(interaction: discord.Interaction):
    wait = check_cooldown(interaction.user.id, "question")
    if wait:
        await interaction.response.send_message(
            f"⏳ Wait **{int(wait)}s** before asking a new question!\nانتظر **{int(wait)} ثانية** قبل سؤال جديد!", ephemeral=True
        )
        return
    set_cooldown(interaction.user.id, "question")
    q = random.choice(QUESTIONS)
    embed = discord.Embed(
        title="❓ Question! | سؤال!",
        description=f"**{q}**\n\n> Answer in the chat! | اكتب جوابك في الشات 👇",
        color=discord.Color.purple()
    )
    embed.set_footer(text=f"Asked by | من: {interaction.user.display_name}")
    await interaction.response.send_message(embed=embed)

# ── 📋 Admin Application System ───────────────────────────────────────────────

APPLY_QUESTIONS = [
    ("1️⃣", "What is your name? | ما اسمك؟"),
    ("2️⃣", "How old are you? | كم عمرك؟"),
    ("3️⃣", "Where are you from? | من وين أنت؟"),
    ("4️⃣", "What is your experience in moderation/admin? | ما هي خبرتك في الإدارة؟"),
    ("5️⃣", "When are you available? (days/hours) | متى تكون متاح؟ (أيام/ساعات)"),
]

def make_application_view(applicant_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(discord.ui.Button(
        label="✅ Accept | قبول",
        style=discord.ButtonStyle.success,
        custom_id=f"apply_accept:{applicant_id}"
    ))
    view.add_item(discord.ui.Button(
        label="❌ Deny | رفض",
        style=discord.ButtonStyle.danger,
        custom_id=f"apply_deny:{applicant_id}"
    ))
    return view


async def _disable_application_buttons(interaction: discord.Interaction):
    disabled_view = discord.ui.View(timeout=None)
    for item in interaction.message.components:
        for child in item.children:
            btn = discord.ui.Button(
                label=child.label,
                style=child.style,
                custom_id=child.custom_id,
                disabled=True
            )
            disabled_view.add_item(btn)
    await interaction.message.edit(view=disabled_view)


@bot.event
async def on_interaction(interaction: discord.Interaction):
    if interaction.type != discord.InteractionType.component:
        return

    custom_id: str = interaction.data.get("custom_id", "")

    if custom_id.startswith("apply_accept:") or custom_id.startswith("apply_deny:"):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "❌ Admins only! | للأدمن فقط!", ephemeral=True
            )
            return

        try:
            applicant_id = int(custom_id.split(":")[1])
        except (IndexError, ValueError):
            await interaction.response.send_message("❌ Invalid button data.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        if custom_id.startswith("apply_accept:"):
            settings = load_settings()
            admin_role_id = settings.get("admin_role_id")

            try:
                member = await interaction.guild.fetch_member(applicant_id)
            except discord.NotFound:
                await interaction.followup.send(
                    "❌ Member not found in server! | العضو ما موجود في السيرفر!", ephemeral=True
                )
                return
            except discord.HTTPException:
                await interaction.followup.send(
                    "❌ Failed to fetch member. Try again. | فشل جلب العضو، حاول مرة ثانية.", ephemeral=True
                )
                return

            if admin_role_id:
                role = interaction.guild.get_role(int(admin_role_id))
                if role:
                    try:
                        await member.add_roles(role)
                    except discord.Forbidden:
                        await interaction.followup.send(
                            "❌ I don't have permission to assign roles! | ما عندي صلاحية إعطاء رتب!", ephemeral=True
                        )
                        return

            try:
                dm = await member.create_dm()
                dm_embed = discord.Embed(
                    title="🎉 Application Accepted! | طلبك قُبل!",
                    description="Congratulations! Your admin application has been **accepted**.\n"
                                "مبروك! طلبك للإدارة تم **قبوله**.\n\n"
                                "Welcome to the team! | أهلاً في الفريق! 🎊",
                    color=discord.Color.green()
                )
                await dm.send(embed=dm_embed)
            except discord.Forbidden:
                pass

            old_desc = interaction.message.embeds[0].description if interaction.message.embeds else ""
            new_embed = discord.Embed(
                title="📋 Admin Application | طلب إدارة",
                description=old_desc,
                color=discord.Color.green()
            )
            new_embed.set_footer(text=f"✅ Accepted by {interaction.user.display_name} | تم القبول")
            await _disable_application_buttons(interaction)
            await interaction.message.edit(embed=new_embed)
            await interaction.followup.send(
                f"✅ {member.mention} has been accepted and given the admin role!\nتم قبوله وإعطائه الرتبة!",
                ephemeral=True
            )

        elif custom_id.startswith("apply_deny:"):
            try:
                member = await interaction.guild.fetch_member(applicant_id)
            except (discord.NotFound, discord.HTTPException):
                member = None

            if member:
                try:
                    dm = await member.create_dm()
                    dm_embed = discord.Embed(
                        title="❌ Application Denied | طلبك مرفوض",
                        description="Unfortunately, your admin application has been **denied**.\n"
                                    "للأسف، طلبك للإدارة تم **رفضه**.\n\n"
                                    "You can try again later. | تقدر تحاول مرة ثانية لاحقاً.",
                        color=discord.Color.red()
                    )
                    await dm.send(embed=dm_embed)
                except discord.Forbidden:
                    pass

            old_desc = interaction.message.embeds[0].description if interaction.message.embeds else ""
            new_embed = discord.Embed(
                title="📋 Admin Application | طلب إدارة",
                description=old_desc,
                color=discord.Color.red()
            )
            new_embed.set_footer(text=f"❌ Denied by {interaction.user.display_name} | تم الرفض")
            await _disable_application_buttons(interaction)
            await interaction.message.edit(embed=new_embed)
            await interaction.followup.send(
                "❌ Application denied. The user has been notified via DM.\nتم الرفض. تم إبلاغ المستخدم عبر الخاصة.",
                ephemeral=True
            )


class ApplyButtonView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📋 Apply for Admin | تقدّم للإدارة", style=discord.ButtonStyle.primary, custom_id="open_apply")
    async def open_apply(self, interaction: discord.Interaction, button: discord.ui.Button):
        user = interaction.user
        if user.id in active_applications:
            await interaction.response.send_message(
                "⏳ You already have an active application in your DMs!\nعندك طلب شغّال بالفعل في رسائلك الخاصة!",
                ephemeral=True
            )
            return

        active_applications[user.id] = {
            "step": 0,
            "answers": [],
            "guild_id": interaction.guild_id
        }

        try:
            dm = await user.create_dm()
            intro_embed = discord.Embed(
                title="📋 Admin Application | طلب إدارة",
                description="Welcome! I'll ask you **5 questions** for the admin application.\n"
                            "أهلاً! راح أسألك **5 أسئلة** لطلب الإدارة.\n\n"
                            "Please answer each question in the chat below. 👇\n"
                            "أجب على كل سؤال في المحادثة أدناه. 👇",
                color=discord.Color.blue()
            )
            await dm.send(embed=intro_embed)
            q_embed = discord.Embed(
                title=f"{APPLY_QUESTIONS[0][0]} Question 1/5 | سؤال 1/5",
                description=f"**{APPLY_QUESTIONS[0][1]}**",
                color=discord.Color.blue()
            )
            await dm.send(embed=q_embed)
            await interaction.response.send_message(
                "📩 Check your DMs! I've sent you the application questions.\nتحقق من رسائلك الخاصة! أرسلت لك الأسئلة.",
                ephemeral=True
            )
        except discord.Forbidden:
            del active_applications[user.id]
            await interaction.response.send_message(
                "❌ I can't DM you! Please enable DMs from server members.\n"
                "ما أقدر أرسل لك خاصة! فعّل استقبال الرسائل الخاصة من أعضاء السيرفر.",
                ephemeral=True
            )


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    if isinstance(message.channel, discord.DMChannel):
        user_id = message.author.id
        if user_id not in active_applications:
            return

        state = active_applications[user_id]
        step = state["step"]
        state["answers"].append(message.content)
        step += 1
        state["step"] = step

        if step < len(APPLY_QUESTIONS):
            q_embed = discord.Embed(
                title=f"{APPLY_QUESTIONS[step][0]} Question {step+1}/5 | سؤال {step+1}/5",
                description=f"**{APPLY_QUESTIONS[step][1]}**",
                color=discord.Color.blue()
            )
            await message.channel.send(embed=q_embed)
        else:
            answers = state["answers"]
            guild_id = state["guild_id"]
            del active_applications[user_id]

            done_embed = discord.Embed(
                title="✅ Application Submitted! | تم إرسال الطلب!",
                description="Your application has been sent to the admins for review.\n"
                            "تم إرسال طلبك للمراجعة من قِبل الإدارة.\n\n"
                            "You'll be notified of the result via DM. | ستعلم بالنتيجة عبر رسالة خاصة.",
                color=discord.Color.green()
            )
            await message.channel.send(embed=done_embed)

            settings = load_settings()
            apply_channel_id = settings.get("apply_channel_id")
            if not apply_channel_id:
                return

            channel = bot.get_channel(int(apply_channel_id))
            if not channel:
                return

            result_embed = discord.Embed(
                title="📋 New Admin Application | طلب إدارة جديد",
                color=discord.Color.gold()
            )
            result_embed.set_author(
                name=f"{message.author.display_name} ({message.author})",
                icon_url=message.author.display_avatar.url
            )
            labels = ["Name | الاسم", "Age | العمر", "From | من وين", "Experience | الخبرة", "Availability | التوفر"]
            desc = ""
            for i, (label, answer) in enumerate(zip(labels, answers)):
                desc += f"**{APPLY_QUESTIONS[i][0]} {label}:**\n{answer}\n\n"
            result_embed.description = desc
            result_embed.set_footer(text=f"User ID: {user_id}")

            view = make_application_view(applicant_id=user_id)
            await channel.send(embed=result_embed, view=view)

    await bot.process_commands(message)


@bot.tree.command(name="setapply", description="📌 Set the channel for admin applications | حدد روم طلبات الإدارة")
@app_commands.describe(channel="The channel where applications will be sent | الروم اللي تيجي فيه الطلبات")
@app_commands.checks.has_permissions(administrator=True)
async def setapply_cmd(interaction: discord.Interaction, channel: discord.TextChannel):
    settings = load_settings()
    settings["apply_channel_id"] = str(channel.id)
    save_settings(settings)
    await interaction.response.send_message(
        f"✅ Admin applications will now be sent to {channel.mention}!\n"
        f"طلبات الإدارة راح تيجي في {channel.mention} من الحين!",
        ephemeral=True
    )

@setapply_cmd.error
async def setapply_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message("❌ Admins only! | للأدمن فقط!", ephemeral=True)


@bot.tree.command(name="adminrole", description="🔑 Set the role given to accepted applicants | حدد الرتبة اللي تعطى عند القبول")
@app_commands.describe(role="The admin role to assign | الرتبة اللي تعطى")
@app_commands.checks.has_permissions(administrator=True)
async def adminrole_cmd(interaction: discord.Interaction, role: discord.Role):
    settings = load_settings()
    settings["admin_role_id"] = str(role.id)
    save_settings(settings)
    await interaction.response.send_message(
        f"✅ Accepted applicants will receive the **{role.name}** role!\n"
        f"المقبولين راح يحصلون على رتبة **{role.name}**!",
        ephemeral=True
    )

@adminrole_cmd.error
async def adminrole_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message("❌ Admins only! | للأدمن فقط!", ephemeral=True)


@bot.tree.command(name="applypanel", description="📋 Post the admin application panel | أرسل لوحة طلبات الإدارة")
@app_commands.checks.has_permissions(administrator=True)
async def applypanel_cmd(interaction: discord.Interaction):
    embed = discord.Embed(
        title="📋 Apply for Admin | تقدّم للإدارة",
        description="Want to join the admin team? Click the button below to apply!\n"
                    "تبي تنضم لفريق الإدارة؟ اضغط الزر أدناه للتقديم!\n\n"
                    "**Requirements | الشروط:**\n"
                    "• Be active in the server | تكون نشيط في السيرفر\n"
                    "• Be respectful to all members | تكون محترم مع الجميع\n"
                    "• Have experience in moderation | عندك خبرة في الإدارة\n\n"
                    "📩 The application will be sent to you in DMs.\n"
                    "📩 الطلب راح يجيك في الرسائل الخاصة.",
        color=discord.Color.blue()
    )
    embed.set_footer(text="Admin Team | فريق الإدارة")
    view = ApplyButtonView()
    await interaction.response.send_message(embed=embed, view=view)

@applypanel_cmd.error
async def applypanel_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message("❌ Admins only! | للأدمن فقط!", ephemeral=True)


# ── 🛡️ Moderation & Security ──────────────────────────────────────────────────

def load_warnings() -> dict:
    if os.path.exists(WARNINGS_FILE):
        with open(WARNINGS_FILE, "r") as f:
            return json.load(f)
    return {}

def save_warnings(data: dict):
    with open(WARNINGS_FILE, "w") as f:
        json.dump(data, f)

# Anti-spam: user_id → list of recent message timestamps
spam_tracker: dict[int, list] = {}

BAD_WORDS = [
    "كس", "طيز", "زب", "شرموط", "عاهر", "لعنة", "fuck", "shit", "bitch",
    "ass", "damn", "cunt", "nigger", "nigga", "bastard", "whore", "slut"
]

LINK_PATTERN = r"(https?://|www\.|discord\.gg/|\.com|\.net|\.org|\.io)"


def parse_duration(duration_str: str) -> int | None:
    """Parse duration string like 10m, 2h, 1d into seconds."""
    duration_str = duration_str.strip().lower()
    if duration_str.endswith("s"):
        return int(duration_str[:-1])
    elif duration_str.endswith("m"):
        return int(duration_str[:-1]) * 60
    elif duration_str.endswith("h"):
        return int(duration_str[:-1]) * 3600
    elif duration_str.endswith("d"):
        return int(duration_str[:-1]) * 86400
    return None


def mod_error_handler(perm: str):
    async def handler(interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, app_commands.MissingPermissions):
            await interaction.response.send_message(
                f"❌ You need **{perm}** permission! | تحتاج صلاحية **{perm}**!", ephemeral=True
            )
    return handler


# ── /kick ──────────────────────────────────────────────────────────────────────
@bot.tree.command(name="kick", description="👟 Kick a user from the server | طرد عضو من السيرفر")
@app_commands.describe(member="Member to kick | العضو", reason="Reason | السبب")
@app_commands.checks.has_permissions(kick_members=True)
async def kick_cmd(interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided | لا يوجد سبب"):
    if member.top_role >= interaction.user.top_role:
        await interaction.response.send_message(
            "❌ You can't kick someone with an equal or higher role! | ما تقدر تطرد شخص برتبة مساوية أو أعلى!", ephemeral=True
        )
        return
    await member.kick(reason=reason)
    embed = discord.Embed(
        title="👟 Member Kicked | تم الطرد",
        description=f"**{member.mention}** has been kicked.\nتم طرد **{member.mention}**\n\n"
                    f"📝 **Reason | السبب:** {reason}\n"
                    f"🛡️ **By | بواسطة:** {interaction.user.mention}",
        color=discord.Color.orange()
    )
    await interaction.response.send_message(embed=embed)
    try:
        dm_embed = discord.Embed(
            title=f"👟 You were kicked from {interaction.guild.name}",
            description=f"تم طردك من **{interaction.guild.name}**\n\n📝 **Reason | السبب:** {reason}",
            color=discord.Color.orange()
        )
        await member.send(embed=dm_embed)
    except discord.Forbidden:
        pass

kick_cmd.error(mod_error_handler("Kick Members"))


# ── /ban ───────────────────────────────────────────────────────────────────────
@bot.tree.command(name="ban", description="🔨 Permanently ban a user | حظر دائم لعضو")
@app_commands.describe(member="Member to ban | العضو", reason="Reason | السبب")
@app_commands.checks.has_permissions(ban_members=True)
async def ban_cmd(interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided | لا يوجد سبب"):
    if member.top_role >= interaction.user.top_role:
        await interaction.response.send_message(
            "❌ You can't ban someone with an equal or higher role! | ما تقدر تحظر شخص برتبة مساوية أو أعلى!", ephemeral=True
        )
        return
    try:
        dm_embed = discord.Embed(
            title=f"🔨 You were banned from {interaction.guild.name}",
            description=f"تم حظرك من **{interaction.guild.name}**\n\n📝 **Reason | السبب:** {reason}",
            color=discord.Color.red()
        )
        await member.send(embed=dm_embed)
    except discord.Forbidden:
        pass
    await member.ban(reason=reason)
    embed = discord.Embed(
        title="🔨 Member Banned | تم الحظر",
        description=f"**{member.mention}** has been permanently banned.\nتم حظر **{member.mention}** بشكل دائم\n\n"
                    f"📝 **Reason | السبب:** {reason}\n"
                    f"🛡️ **By | بواسطة:** {interaction.user.mention}",
        color=discord.Color.red()
    )
    await interaction.response.send_message(embed=embed)

ban_cmd.error(mod_error_handler("Ban Members"))


# ── /timeout ───────────────────────────────────────────────────────────────────
@bot.tree.command(name="timeout", description="🔇 Temporarily mute a user | كتم مؤقت لعضو")
@app_commands.describe(
    member="Member to timeout | العضو",
    duration="Duration e.g. 10m, 1h, 1d | المدة مثل 10m أو 1h",
    reason="Reason | السبب"
)
@app_commands.checks.has_permissions(moderate_members=True)
async def timeout_cmd(interaction: discord.Interaction, member: discord.Member, duration: str, reason: str = "No reason provided | لا يوجد سبب"):
    seconds = parse_duration(duration)
    if seconds is None:
        await interaction.response.send_message(
            "❌ Invalid duration! Use formats like `10m`, `1h`, `2d`\nمدة غير صحيحة! استخدم مثلاً `10m` أو `1h` أو `2d`",
            ephemeral=True
        )
        return
    if seconds > 2419200:
        await interaction.response.send_message(
            "❌ Max timeout is 28 days! | أقصى مدة كتم 28 يوم!", ephemeral=True
        )
        return
    until = discord.utils.utcnow() + __import__("datetime").timedelta(seconds=seconds)
    await member.timeout(until, reason=reason)
    embed = discord.Embed(
        title="🔇 Member Muted | تم الكتم",
        description=f"**{member.mention}** has been timed out for **{duration}**.\n"
                    f"تم كتم **{member.mention}** لمدة **{duration}**\n\n"
                    f"📝 **Reason | السبب:** {reason}\n"
                    f"🛡️ **By | بواسطة:** {interaction.user.mention}",
        color=discord.Color.dark_gray()
    )
    await interaction.response.send_message(embed=embed)
    try:
        dm_embed = discord.Embed(
            title=f"🔇 You were muted in {interaction.guild.name}",
            description=f"تم كتمك في **{interaction.guild.name}** لمدة **{duration}**\n\n📝 **Reason | السبب:** {reason}",
            color=discord.Color.dark_gray()
        )
        await member.send(embed=dm_embed)
    except discord.Forbidden:
        pass

timeout_cmd.error(mod_error_handler("Moderate Members"))


# ── /untimeout ─────────────────────────────────────────────────────────────────
@bot.tree.command(name="untimeout", description="🔊 Remove timeout from a user | رفع الكتم عن عضو")
@app_commands.describe(member="Member to untimeout | العضو")
@app_commands.checks.has_permissions(moderate_members=True)
async def untimeout_cmd(interaction: discord.Interaction, member: discord.Member):
    await member.timeout(None)
    embed = discord.Embed(
        title="🔊 Timeout Removed | تم رفع الكتم",
        description=f"**{member.mention}** can speak again!\nيقدر **{member.mention}** يكلم الحين!\n\n"
                    f"🛡️ **By | بواسطة:** {interaction.user.mention}",
        color=discord.Color.green()
    )
    await interaction.response.send_message(embed=embed)
    try:
        dm_embed = discord.Embed(
            title=f"🔊 Your timeout was removed in {interaction.guild.name}",
            description=f"تم رفع الكتم عنك في **{interaction.guild.name}** ✅",
            color=discord.Color.green()
        )
        await member.send(embed=dm_embed)
    except discord.Forbidden:
        pass

untimeout_cmd.error(mod_error_handler("Moderate Members"))


# ── /warn ──────────────────────────────────────────────────────────────────────
@bot.tree.command(name="warn", description="⚠️ Warn a user | تحذير عضو")
@app_commands.describe(member="Member to warn | العضو", reason="Reason | السبب")
@app_commands.checks.has_permissions(moderate_members=True)
async def warn_cmd(interaction: discord.Interaction, member: discord.Member, reason: str):
    warnings = load_warnings()
    uid = str(member.id)
    if uid not in warnings:
        warnings[uid] = []
    warnings[uid].append({
        "reason": reason,
        "by": str(interaction.user.id),
        "by_name": interaction.user.display_name,
        "time": time.strftime("%Y-%m-%d %H:%M", time.gmtime())
    })
    save_warnings(warnings)
    count = len(warnings[uid])
    embed = discord.Embed(
        title="⚠️ Warning Issued | صدر تحذير",
        description=f"**{member.mention}** has been warned.\nتم تحذير **{member.mention}**\n\n"
                    f"📝 **Reason | السبب:** {reason}\n"
                    f"🔢 **Total Warnings | إجمالي التحذيرات:** {count}\n"
                    f"🛡️ **By | بواسطة:** {interaction.user.mention}",
        color=discord.Color.yellow()
    )
    await interaction.response.send_message(embed=embed)
    try:
        dm_embed = discord.Embed(
            title=f"⚠️ Warning in {interaction.guild.name}",
            description=f"لقيت تحذيراً في **{interaction.guild.name}**\n\n"
                        f"📝 **Reason | السبب:** {reason}\n"
                        f"🔢 **Your total warnings | مجموع تحذيراتك:** {count}",
            color=discord.Color.yellow()
        )
        await member.send(embed=dm_embed)
    except discord.Forbidden:
        pass

warn_cmd.error(mod_error_handler("Moderate Members"))


# ── /warnings ──────────────────────────────────────────────────────────────────
@bot.tree.command(name="warnings", description="📋 View a user's warnings | عرض تحذيرات عضو")
@app_commands.describe(member="Member to check | العضو")
async def warnings_cmd(interaction: discord.Interaction, member: discord.Member):
    warnings = load_warnings()
    uid = str(member.id)
    user_warns = warnings.get(uid, [])
    if not user_warns:
        await interaction.response.send_message(
            f"✅ **{member.display_name}** has no warnings! | ما عنده أي تحذير!", ephemeral=True
        )
        return
    embed = discord.Embed(
        title=f"⚠️ Warnings for {member.display_name} | تحذيرات {member.display_name}",
        color=discord.Color.yellow()
    )
    for i, w in enumerate(user_warns, 1):
        embed.add_field(
            name=f"#{i} — {w['time']}",
            value=f"📝 {w['reason']}\n🛡️ By: {w['by_name']}",
            inline=False
        )
    embed.set_footer(text=f"Total | المجموع: {len(user_warns)} warning(s)")
    await interaction.response.send_message(embed=embed)


# ── /clear ──────────────────────────────────────────────────────────────────────
@bot.tree.command(name="clear", description="🧹 Delete messages in bulk | حذف رسائل بالجملة")
@app_commands.describe(amount="Number of messages to delete (1–100) | عدد الرسائل")
@app_commands.checks.has_permissions(manage_messages=True)
async def clear_cmd(interaction: discord.Interaction, amount: int):
    if amount < 1 or amount > 100:
        await interaction.response.send_message(
            "❌ Amount must be between 1 and 100! | العدد لازم يكون بين 1 و 100!", ephemeral=True
        )
        return
    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=amount)
    await interaction.followup.send(
        f"🧹 Deleted **{len(deleted)}** messages! | تم حذف **{len(deleted)}** رسالة!",
        ephemeral=True
    )

clear_cmd.error(mod_error_handler("Manage Messages"))


# ── /lock ───────────────────────────────────────────────────────────────────────
@bot.tree.command(name="lock", description="🔒 Lock a channel | قفل قناة")
@app_commands.describe(channel="Channel to lock (defaults to current) | القناة")
@app_commands.checks.has_permissions(manage_channels=True)
async def lock_cmd(interaction: discord.Interaction, channel: discord.TextChannel = None):
    target = channel or interaction.channel
    overwrite = target.overwrites_for(interaction.guild.default_role)
    overwrite.send_messages = False
    await target.set_permissions(interaction.guild.default_role, overwrite=overwrite)
    embed = discord.Embed(
        title="🔒 Channel Locked | تم قفل القناة",
        description=f"{target.mention} has been locked. Members can no longer send messages.\n"
                    f"تم قفل {target.mention}. الأعضاء ما يقدرون يكتبون الحين.",
        color=discord.Color.red()
    )
    await interaction.response.send_message(embed=embed)

lock_cmd.error(mod_error_handler("Manage Channels"))


# ── /unlock ──────────────────────────────────────────────────────────────────────
@bot.tree.command(name="unlock", description="🔓 Unlock a channel | فتح قناة")
@app_commands.describe(channel="Channel to unlock (defaults to current) | القناة")
@app_commands.checks.has_permissions(manage_channels=True)
async def unlock_cmd(interaction: discord.Interaction, channel: discord.TextChannel = None):
    target = channel or interaction.channel
    overwrite = target.overwrites_for(interaction.guild.default_role)
    overwrite.send_messages = None
    await target.set_permissions(interaction.guild.default_role, overwrite=overwrite)
    embed = discord.Embed(
        title="🔓 Channel Unlocked | تم فتح القناة",
        description=f"{target.mention} has been unlocked. Members can chat again!\n"
                    f"تم فتح {target.mention}. الأعضاء يقدرون يكتبون الحين!",
        color=discord.Color.green()
    )
    await interaction.response.send_message(embed=embed)

unlock_cmd.error(mod_error_handler("Manage Channels"))


# ── /automod ────────────────────────────────────────────────────────────────────
@bot.tree.command(name="automod", description="🤖 Enable or disable automod | تفعيل أو تعطيل الحماية التلقائية")
@app_commands.describe(toggle="enable or disable | تفعيل أو تعطيل")
@app_commands.choices(toggle=[
    app_commands.Choice(name="enable | تفعيل", value="enable"),
    app_commands.Choice(name="disable | تعطيل", value="disable"),
])
@app_commands.checks.has_permissions(administrator=True)
async def automod_cmd(interaction: discord.Interaction, toggle: app_commands.Choice[str]):
    settings = load_settings()
    enabled = toggle.value == "enable"
    settings["automod"] = enabled
    save_settings(settings)
    if enabled:
        embed = discord.Embed(
            title="🤖 AutoMod Enabled | تم تفعيل الحماية",
            description="AutoMod is now **ON**. Protecting against:\n"
                        "الحماية التلقائية **مفعّلة** الحين. تحمي من:\n\n"
                        "🚫 **Anti-Spam** — Too many messages | رسائل كثيرة\n"
                        "🔗 **Anti-Link** — Unauthorized links | روابط غير مسموحة\n"
                        "🤬 **Bad Words** — Offensive language | الكلام البذيء",
            color=discord.Color.green()
        )
    else:
        embed = discord.Embed(
            title="🤖 AutoMod Disabled | تم تعطيل الحماية",
            description="AutoMod is now **OFF**.\nالحماية التلقائية **معطّلة** الحين.",
            color=discord.Color.red()
        )
    await interaction.response.send_message(embed=embed)

automod_cmd.error(mod_error_handler("Administrator"))


# ── AutoMod on_message handler ─────────────────────────────────────────────────
import re as _re

@bot.listen("on_message")
async def automod_listener(message: discord.Message):
    if message.author.bot:
        return
    if not message.guild:
        return
    if message.author.guild_permissions.manage_messages:
        return

    settings = load_settings()
    if not settings.get("automod", False):
        return

    content_lower = message.content.lower()

    # Bad words filter
    for word in BAD_WORDS:
        if word in content_lower:
            await message.delete()
            try:
                await message.channel.send(
                    f"⚠️ {message.author.mention} Watch your language! | راقب كلامك! (AutoMod)",
                    delete_after=5
                )
            except discord.Forbidden:
                pass
            return

    # Anti-link filter
    if _re.search(LINK_PATTERN, content_lower):
        await message.delete()
        try:
            await message.channel.send(
                f"🔗 {message.author.mention} Links are not allowed here! | الروابط ممنوعة هنا! (AutoMod)",
                delete_after=5
            )
        except discord.Forbidden:
            pass
        return

    # Anti-spam: max 5 messages in 5 seconds
    uid = message.author.id
    now = time.time()
    if uid not in spam_tracker:
        spam_tracker[uid] = []
    spam_tracker[uid] = [t for t in spam_tracker[uid] if now - t < 5]
    spam_tracker[uid].append(now)
    if len(spam_tracker[uid]) >= 5:
        spam_tracker[uid] = []
        try:
            await message.author.timeout(
                discord.utils.utcnow() + __import__("datetime").timedelta(seconds=30),
                reason="AutoMod: Spam"
            )
            await message.channel.send(
                f"🚫 {message.author.mention} Spamming is not allowed! Muted for 30s | الإرسال المتكرر ممنوع! كتمت لـ 30 ثانية (AutoMod)",
                delete_after=8
            )
        except discord.Forbidden:
            pass


bot.run("")