import discord
from discord.ext import commands, tasks
from discord.ui import View, Button
from datetime import datetime, timedelta
import pytz

TOKEN = "MTQwOTAyNzczMTM2MTg5MDQwNA.Gu2gC8.__kcM0tHhCsa602V8sV3pgBe1BjZ3E-TQLMk6U"  # 🔐 Replace with your bot token

intents = discord.Intents.default()
intents.message_content = True
intents.guilds = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ✅ CONFIG
CHANNEL_ID = 1408891302325784657  # Replace with your channel ID
ALLOWED_ROLE_ID = 1408892175302922322  # Replace with your actual role ID
PH_TZ = pytz.timezone("Asia/Manila")

# 🔒 LORDNINE BOSS LIST — DO NOT TOUCH
hourly_bosses = {
    "Venatus": 10, "Viorent": 10, "Ego": 21, "Livera": 24, "Araneo": 24, "Udomiel": 24,
    "Lady Dalia": 18, "General Aquelus": 29, "Amentis": 29, "Baron Braudmore": 32,
    "Wannitas": 48, "Metus": 48, "Duplican": 48, "Shuliar": 35, "Gareth": 32,
    "Titore": 37, "Labra": 35, "Catena": 35
}

scheduled_bosses = {
    "Clemantis": [("Monday", "11:30"), ("Thursday", "19:00")],
    "Saphirus": [("Sunday", "17:00"), ("Tuesday", "11:30")],
    "Neutro": [("Tuesday", "19:00"), ("Thursday", "11:30")],
    "Thymele": [("Monday", "19:00"), ("Wednesday", "11:30")],
    "Milavy": [("Saturday", "15:00")],
    "Ringor": [("Sunday", "17:00")],
    "Roderick": [("Friday", "19:00")],
    "Auraq": [("Sunday", "21:00"), ("Wednesday", "21:00")]
}

active_timers = {}
last_messages = {}

# 🧠 Helpers
def get_next_hourly_respawn(boss):
    now = datetime.now(PH_TZ)
    return now + timedelta(hours=hourly_bosses[boss])

def get_next_scheduled_respawn(boss):
    now = datetime.now(PH_TZ)
    future_times = []

    for day, time_str in scheduled_bosses[boss]:
        hour, minute = map(int, time_str.split(":"))
        day_index = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].index(day)
        days_ahead = (day_index - now.weekday()) % 7
        target_datetime = (now + timedelta(days=days_ahead)).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )
        if target_datetime > now:
            future_times.append(target_datetime)

    return min(future_times) if future_times else None

# 🎮 Button View
class BossView(View):
    def __init__(self, boss_type, author_roles):
        super().__init__(timeout=None)
        self.author_roles = author_roles

        boss_list = hourly_bosses if boss_type == "hourly" else scheduled_bosses
        for boss in boss_list:
            self.add_item(BossButton(boss, boss_type))

class BossButton(Button):
    def __init__(self, boss_name, boss_type):
        super().__init__(label=boss_name, style=discord.ButtonStyle.success)
        self.boss_name = boss_name
        self.boss_type = boss_type

    async def callback(self, interaction: discord.Interaction):
        try:
            await interaction.response.defer()

            if ALLOWED_ROLE_ID not in [r.id for r in interaction.user.roles]:
                await interaction.followup.send("⛔ You don’t have permission to use this.")
                return

            if self.boss_type == "hourly":
                respawn_time = get_next_hourly_respawn(self.boss_name)
            else:
                respawn_time = get_next_scheduled_respawn(self.boss_name)

            if not respawn_time:
                await interaction.followup.send("⚠️ Could not calculate respawn time.")
                return

            active_timers[self.boss_name] = {
                "respawn": respawn_time,
                "warned": False
            }

            now_pst = datetime.now(PH_TZ)
            hours_until = round((respawn_time - now_pst).total_seconds() / 3600, 2)
            day_of_week = respawn_time.strftime('%A')
            date_str = respawn_time.strftime('%Y-%m-%d')
            time_str = respawn_time.strftime('%H:%M PST')

            defeated_msg = (
                f"━━━━━━━━━━━━━━━━━━━━━━\n"
                f"📍 **`{self.boss_name}` Defeated**\n\n"
                f"🕒 **Time Defeated:** `{now_pst.strftime('%H:%M PST')}`\n"
                f"⏳ **Respawn In:** `{hours_until} hours`\n"
                f"📅 **Respawn Time:** `{time_str}` on `{day_of_week}, {date_str}`\n\n"
                f"🔔 A notification will be sent when `{self.boss_name}` may respawn.\n"
                f"━━━━━━━━━━━━━━━━━━━━━━"
            )

            channel = bot.get_channel(CHANNEL_ID)

            if self.boss_name in last_messages:
                try:
                    old_msg = await channel.fetch_message(last_messages[self.boss_name])
                    await old_msg.delete()
                except discord.NotFound:
                    pass

            new_msg = await channel.send(defeated_msg)
            last_messages[self.boss_name] = new_msg.id

        except Exception as e:
            await interaction.followup.send(f"⚠️ Error: {e}")

# 🧭 Commands
@bot.command()
async def boss(ctx, category: str = None):
    if ctx.channel.id != CHANNEL_ID:
        return

    if category not in ["hourly", "scheduled"]:
        await ctx.send("⚠️ Use `!boss hourly` or `!boss scheduled`.")
        return

    view = BossView(category, ctx.author.roles)
    await ctx.send(f"🧭 {category.capitalize()} Boss Panel:", view=view)

@bot.command(name="hourly")
async def hourly_panel(ctx):
    if ctx.channel.id != CHANNEL_ID:
        return
    view = BossView("hourly", ctx.author.roles)
    await ctx.send("🧭 Hour-Based Boss Panel:", view=view)

@bot.command(name="scheduled")
async def scheduled_panel(ctx):
    if ctx.channel.id != CHANNEL_ID:
        return
    view = BossView("scheduled", ctx.author.roles)
    await ctx.send("🧭 Scheduled Boss Panel:", view=view)

# 🔁 Respawn Checker
@tasks.loop(seconds=60)
async def check_respawns():
    now = datetime.now(PH_TZ)
    for boss, data in list(active_timers.items()):
        respawn_time = data["respawn"]
        warned = data["warned"]
        channel = bot.get_channel(CHANNEL_ID)

        # ⏳ 5-minute warning
        if not warned and (respawn_time - now).total_seconds() <= 300:
            await channel.send(f"⚠️ @everyone `{boss}` will respawn in **5 minutes**. Prepare yourselves!")
            active_timers[boss]["warned"] = True

        # ⏰ Final ping
        if now >= respawn_time:
            await channel.send(f"⏰ @everyone `{boss}` may respawn now.")
            del active_timers[boss]

@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user}")
    check_respawns.start()

bot.run(TOKEN)
