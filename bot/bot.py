import os
import logging
import asyncio
import uuid
import re
from datetime import datetime
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ChatPermissions
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters, ConversationHandler
)
from telegram.constants import ParseMode

from database import (
    init_db, get_setting, set_setting, create_bet, get_bet, update_bet,
    add_tip_verification, verify_tip, log_admin_action,
    get_all_bets, get_stats, get_user_stats, cancel_bet, get_all_settings
)
from games import (
    GAME_CONFIG, get_game_emoji, get_game_name,
    determine_winner, calculate_payout, format_game_result
)

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ["BOT_TOKEN"]
API_ID = int(os.environ.get("TELEGRAM_API_ID", "0"))
API_HASH = os.environ.get("TELEGRAM_API_HASH", "")
PHONE = os.environ.get("TELEGRAM_PHONE", "")
ADMIN_ID = 2139807311
CASINO_ACCOUNT = "@AdsRewardCasino"
TIP_BOT = "@cctip_bot"
HOUSE_FEE_PERCENT = 5.5

# Conversation states for /login flow
WAITING_CODE = 1
WAITING_2FA = 2

# Temporary login state storage (in-memory)
_login_clients = {}

# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────
def make_bet_id():
    return str(uuid.uuid4())[:8].upper()

def is_admin(user_id):
    return user_id == ADMIN_ID

async def restrict_chat(bot, chat_id, restrict=True):
    try:
        if restrict:
            perms = ChatPermissions(can_send_messages=False)
        else:
            perms = ChatPermissions(
                can_send_messages=True,
                can_send_polls=True,
                can_send_other_messages=True,
                can_add_web_page_previews=True,
            )
        await bot.set_chat_permissions(chat_id=chat_id, permissions=perms)
    except Exception as e:
        logger.warning(f"Could not set chat permissions: {e}")

# ─────────────────────────────────────────────
# /start
# ─────────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "🎰 *Welcome to CwalletCasino Bot!*\n\n"
        "The premier PvP crypto casino on Telegram.\n\n"
        "💰 *Currency:* USDT\n"
        "🏦 *Casino Account:* " + CASINO_ACCOUNT + "\n\n"
        "🎮 *Available Games:*\n"
        "🎲 Dice | ⚽ Football | 🎰 Slots\n"
        "🎯 Darts | 🏀 Basketball | 🎳 Bowling\n\n"
        "📌 *How to play:*\n"
        "1. Use /bet to create a bet\n"
        "2. Tip USDT to " + CASINO_ACCOUNT + " to confirm\n"
        "3. Wait for an opponent to accept\n"
        "4. Play and win!\n\n"
        "Use /help for full instructions."
    )
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

# ─────────────────────────────────────────────
# /help
# ─────────────────────────────────────────────
async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 *CwalletCasino Help*\n\n"
        "*Commands:*\n"
        "/bet — Create a new bet\n"
        "/mybets — View your active bets\n"
        "/stats — View your statistics\n"
        "/cancel \\[bet\\_id\\] — Cancel your pending bet\n\n"
        "*How Betting Works:*\n"
        "1\\. /bet → Choose game → Choose amount\n"
        "2\\. Bot shows tip command — you tip USDT to casino\n"
        "3\\. Casino confirms → bet pinned in chat\n"
        "4\\. Acceptor tips same amount → game starts\n"
        "5\\. Bot rolls dice for both players\n"
        "6\\. Winner receives payout \\(minus 5\\.5% fee\\)\n\n"
        "*Tip format:*\n"
        "`/tip [amount] usdt @AdsRewardCasino`\n\n"
        "*House Fee:* 5\\.5% of pot\n"
        "*Min Bet:* 0\\.02 USDT\n"
        "*Tie:* Full refund to both players"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN_V2)

# ─────────────────────────────────────────────
# /bet — Start bet creation flow
# ─────────────────────────────────────────────
async def bet_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    maintenance = get_setting("maintenance_mode")
    if maintenance == "true" and not is_admin(update.effective_user.id):
        await update.message.reply_text("⚠️ Casino is currently under maintenance. Please try again later.")
        return

    keyboard = []
    row = []
    for i, (key, game) in enumerate(GAME_CONFIG.items()):
        row.append(InlineKeyboardButton(
            f"{game['icon']} {game['name']}",
            callback_data=f"game_select:{key}"
        ))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)

    await update.message.reply_text(
        "🎮 *Choose your game:*",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode=ParseMode.MARKDOWN
    )

# ─────────────────────────────────────────────
# Game & amount selection callbacks
# ─────────────────────────────────────────────
async def game_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    game_type = query.data.split(":")[1]
    game = GAME_CONFIG[game_type]
    context.user_data["selected_game"] = game_type

    keyboard = [
        [
            InlineKeyboardButton("0.02 USDT", callback_data=f"amount_select:{game_type}:0.02"),
            InlineKeyboardButton("0.05 USDT", callback_data=f"amount_select:{game_type}:0.05"),
            InlineKeyboardButton("0.10 USDT", callback_data=f"amount_select:{game_type}:0.10"),
        ],
        [InlineKeyboardButton("✏️ Custom Amount", callback_data=f"amount_custom:{game_type}")],
        [InlineKeyboardButton("« Back", callback_data="bet_back")]
    ]

    await query.edit_message_text(
        f"{game['icon']} *{game['name']}*\n_{game['description']}_\n\n💰 *Choose bet amount:*",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode=ParseMode.MARKDOWN
    )

async def amount_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    _, game_type, amount_str = query.data.split(":")
    await confirm_bet_creation(query, context, game_type, float(amount_str))

async def amount_custom(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    game_type = query.data.split(":")[1]
    context.user_data["awaiting_custom_amount"] = game_type
    await query.edit_message_text("✏️ Enter custom amount in USDT (minimum 0.02):\n\nType the amount and send it.")

async def bet_back(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = []
    row = []
    for i, (key, game) in enumerate(GAME_CONFIG.items()):
        row.append(InlineKeyboardButton(f"{game['icon']} {game['name']}", callback_data=f"game_select:{key}"))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    await query.edit_message_text("🎮 *Choose your game:*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN)

async def confirm_bet_creation(query, context, game_type, amount):
    user = query.from_user
    game = GAME_CONFIG[game_type]
    bet_id = make_bet_id()
    create_bet(bet_id, user.id, user.username or user.first_name, amount, game_type, query.message.chat_id)
    add_tip_verification(bet_id, user.id, amount, "create")
    tip_cmd = f"/tip {amount} usdt {CASINO_ACCOUNT}"
    text = (
        f"🎰 *Bet Created!*\n\n"
        f"🆔 Bet ID: `{bet_id}`\n"
        f"{game['icon']} Game: *{game['name']}*\n"
        f"💰 Amount: *{amount} USDT*\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📤 *Send your tip now:*\n\n"
        f"`{tip_cmd}`\n\n"
        f"Then forward the confirmation from @cctip\\_bot here.\n\n"
        f"⏳ Waiting for your payment..."
    )
    keyboard = [[InlineKeyboardButton("❌ Cancel Bet", callback_data=f"cancel_bet:{bet_id}")]]
    await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))

async def handle_custom_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game_type = context.user_data.get("awaiting_custom_amount")
    if not game_type:
        return False
    try:
        amount = float(update.message.text.strip().replace(",", "."))
        if amount < 0.02:
            await update.message.reply_text("❌ Minimum bet is 0.02 USDT. Try again:")
            return True
        context.user_data.pop("awaiting_custom_amount", None)
        user = update.effective_user
        game = GAME_CONFIG[game_type]
        bet_id = make_bet_id()
        create_bet(bet_id, user.id, user.username or user.first_name, amount, game_type, update.effective_chat.id)
        add_tip_verification(bet_id, user.id, amount, "create")
        tip_cmd = f"/tip {amount} usdt {CASINO_ACCOUNT}"
        text = (
            f"🎰 *Bet Created!*\n\n"
            f"🆔 Bet ID: `{bet_id}`\n"
            f"{game['icon']} Game: *{game['name']}*\n"
            f"💰 Amount: *{amount} USDT*\n\n"
            f"📤 *Send your tip now:*\n\n"
            f"`{tip_cmd}`\n\n"
            f"Then forward the confirmation from @cctip\\_bot here.\n\n"
            f"⏳ Waiting for your payment..."
        )
        keyboard = [[InlineKeyboardButton("❌ Cancel Bet", callback_data=f"cancel_bet:{bet_id}")]]
        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))
        return True
    except ValueError:
        await update.message.reply_text("❌ Invalid amount. Enter a number like: 0.5")
        return True

# ─────────────────────────────────────────────
# Cancel bet
# ─────────────────────────────────────────────
async def cancel_bet_btn(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    bet_id = query.data.split(":")[1]
    bet = get_bet(bet_id)
    if not bet:
        await query.edit_message_text("❌ Bet not found.")
        return
    if bet["creator_id"] != query.from_user.id and not is_admin(query.from_user.id):
        await query.answer("You can only cancel your own bets.", show_alert=True)
        return
    if bet["status"] not in ("awaiting_payment", "pending"):
        await query.answer("This bet cannot be cancelled now.", show_alert=True)
        return
    cancel_bet(bet_id)
    await query.edit_message_text(f"✅ Bet `{bet_id}` cancelled.", parse_mode=ParseMode.MARKDOWN)

async def cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /cancel <bet_id>")
        return
    bet_id = context.args[0].upper()
    bet = get_bet(bet_id)
    if not bet:
        await update.message.reply_text("❌ Bet not found.")
        return
    if bet["creator_id"] != update.effective_user.id and not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ You can only cancel your own bets.")
        return
    if bet["status"] not in ("awaiting_payment", "pending"):
        await update.message.reply_text("❌ This bet cannot be cancelled.")
        return
    cancel_bet(bet_id)
    await update.message.reply_text(f"✅ Bet `{bet_id}` cancelled.", parse_mode=ParseMode.MARKDOWN)

# ─────────────────────────────────────────────
# Accept bet button
# ─────────────────────────────────────────────
async def accept_bet_btn(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    bet_id = query.data.split(":")[1]
    bet = get_bet(bet_id)
    if not bet:
        await query.answer("Bet not found.", show_alert=True)
        return
    if bet["status"] != "pending":
        await query.answer("This bet is no longer open.", show_alert=True)
        return
    if bet["creator_id"] == query.from_user.id:
        await query.answer("You cannot accept your own bet!", show_alert=True)
        return
    user = query.from_user
    acceptor_name = user.username or user.first_name
    update_bet(bet_id, status="awaiting_acceptance", acceptor_id=user.id, acceptor_username=acceptor_name)
    game = GAME_CONFIG[bet["game_type"]]
    tip_cmd = f"/tip {bet['amount']} usdt {CASINO_ACCOUNT}"
    text = (
        f"⚔️ *Accepting Bet `{bet_id}`*\n\n"
        f"{game['icon']} Game: *{game['name']}*\n"
        f"💰 Amount: *{bet['amount']} USDT*\n\n"
        f"📤 *Send your payment now:*\n\n"
        f"`{tip_cmd}`\n\n"
        f"Forward the @cctip\\_bot confirmation here to start the game!\n\n"
        f"⏳ Waiting for your payment..."
    )
    await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN)

# ─────────────────────────────────────────────
# Tip detection from forwarded @cctip_bot messages
# ─────────────────────────────────────────────
async def detect_tip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg:
        return
    text = (msg.text or "") + " " + (msg.caption or "")
    tip_pattern = re.compile(r'USDT\s*\+(\d+\.?\d*)\s+(\w+)', re.IGNORECASE)
    match = tip_pattern.search(text)
    if not match:
        return
    tip_amount = float(match.group(1))
    tip_sender = match.group(2).lower().strip("@")
    await process_tip_confirmation(context.bot, msg.chat_id, msg.from_user, tip_sender, tip_amount, msg)

async def process_tip_confirmation(bot, chat_id, from_user, tip_sender, tip_amount, msg):
    import psycopg2.extras
    from database import get_conn
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT * FROM bets WHERE chat_id = %s AND status = 'awaiting_payment'
        AND ABS(amount - %s) < 0.001 ORDER BY created_at DESC LIMIT 1
    """, (chat_id, tip_amount))
    creator_bet = cur.fetchone()
    cur.execute("""
        SELECT * FROM bets WHERE chat_id = %s AND status = 'awaiting_acceptance'
        AND ABS(amount - %s) < 0.001 ORDER BY created_at DESC LIMIT 1
    """, (chat_id, tip_amount))
    acceptor_bet = cur.fetchone()
    cur.close()
    conn.close()

    if creator_bet:
        bet = dict(creator_bet)
        bet_id = bet["bet_id"]
        update_bet(bet_id, status="pending")
        game = GAME_CONFIG[bet["game_type"]]
        payout, fee = calculate_payout(bet["amount"])
        creator_name = bet["creator_username"] or f"User{bet['creator_id']}"
        pin_text = (
            f"🎰 *NEW BET — OPEN FOR ACCEPTANCE*\n\n"
            f"🆔 Bet ID: `{bet_id}`\n"
            f"{game['icon']} Game: *{game['name']}*\n"
            f"💰 Amount: *{bet['amount']} USDT each*\n"
            f"🏆 Winner gets: *{payout} USDT*\n"
            f"🏦 House fee: {fee} USDT\n\n"
            f"👤 Creator: @{creator_name}\n"
            f"🔍 Status: 🟢 Open\n\n"
            f"📤 *To accept:*\n"
            f"1. Click button below\n"
            f"2. Send: `/tip {bet['amount']} usdt {CASINO_ACCOUNT}`\n"
            f"3. Forward confirmation here"
        )
        keyboard = [[InlineKeyboardButton(f"✅ Accept Bet ({bet['amount']} USDT)", callback_data=f"accept_bet:{bet_id}")]]
        pin_msg = await bot.send_message(chat_id=chat_id, text=pin_text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))
        try:
            await bot.pin_chat_message(chat_id=chat_id, message_id=pin_msg.message_id, disable_notification=True)
        except Exception as e:
            logger.warning(f"Could not pin: {e}")
        update_bet(bet_id, pinned_message_id=pin_msg.message_id)
        await bot.send_message(chat_id=chat_id, text=f"✅ Payment confirmed! Bet `{bet_id}` is now live!", parse_mode=ParseMode.MARKDOWN)

    elif acceptor_bet:
        bet = dict(acceptor_bet)
        bet_id = bet["bet_id"]
        acceptor_id = from_user.id if from_user else None
        acceptor_username = (from_user.username or from_user.first_name) if from_user else tip_sender
        update_bet(bet_id, acceptor_id=acceptor_id, acceptor_username=acceptor_username, status="in_progress", accepted_at=datetime.now())
        if bet.get("pinned_message_id"):
            try:
                await bot.unpin_chat_message(chat_id=chat_id, message_id=bet["pinned_message_id"])
            except Exception as e:
                logger.warning(f"Could not unpin: {e}")
        game = GAME_CONFIG[bet["game_type"]]
        creator_name = bet["creator_username"] or f"User{bet['creator_id']}"
        match_msg = (
            f"⚔️ *MATCH CONFIRMED!*\n\n"
            f"🆔 Bet ID: `{bet_id}`\n"
            f"{game['icon']} Game: *{game['name']}*\n"
            f"💰 Amount: *{bet['amount']} USDT each*\n\n"
            f"👤 @{creator_name}  VS  👤 @{acceptor_username}\n\n"
            f"🎲 *Rolling...*"
        )
        await bot.send_message(chat_id=chat_id, text=match_msg, parse_mode=ParseMode.MARKDOWN)
        await restrict_chat(bot, chat_id, restrict=True)
        creator_dice = await bot.send_dice(chat_id=chat_id, emoji=game["emoji"])
        creator_score = creator_dice.dice.value
        await asyncio.sleep(3)
        acceptor_dice = await bot.send_dice(chat_id=chat_id, emoji=game["emoji"])
        acceptor_score = acceptor_dice.dice.value
        await asyncio.sleep(3)
        winner = determine_winner(bet["game_type"], creator_score, acceptor_score)
        payout, fee = calculate_payout(bet["amount"])
        if winner == "tie":
            winner_id, winner_username = None, None
            result_text = (
                f"🤝 *TIE!*\n\n"
                f"{game['icon']} @{creator_name}: *{creator_score}*\n"
                f"{game['icon']} @{acceptor_username}: *{acceptor_score}*\n\n"
                f"💸 Refund: *{bet['amount']} USDT* to each player"
            )
            casino_msg = (
                f"🔔 *CASINO ACTION REQUIRED*\n\n"
                f"Bet `{bet_id}` — TIE\n\n"
                f"Send refunds:\n"
                f"`/tip {bet['amount']} usdt @{creator_name}`\n"
                f"`/tip {bet['amount']} usdt @{acceptor_username}`"
            )
        else:
            if winner == "creator":
                winner_id, winner_username, loser = bet["creator_id"], creator_name, acceptor_username
            else:
                winner_id, winner_username, loser = acceptor_id, acceptor_username, creator_name
            result_text = (
                f"🏆 *WINNER: @{winner_username}!*\n\n"
                f"{game['icon']} @{creator_name}: *{creator_score}*\n"
                f"{game['icon']} @{acceptor_username}: *{acceptor_score}*\n\n"
                f"💰 Payout: *{payout} USDT*\n"
                f"🏦 House fee: {fee} USDT"
            )
            casino_msg = (
                f"🔔 *CASINO ACTION REQUIRED*\n\n"
                f"Bet `{bet_id}` — WON by @{winner_username}\n\n"
                f"Send payout:\n"
                f"`/tip {payout} usdt @{winner_username}`"
            )
        update_bet(bet_id, status="completed", creator_score=creator_score, acceptor_score=acceptor_score,
                   winner_id=winner_id, winner_username=winner_username, payout_amount=payout,
                   house_fee=fee, completed_at=datetime.now())
        await bot.send_message(chat_id=chat_id, text=result_text, parse_mode=ParseMode.MARKDOWN)
        try:
            await bot.send_message(chat_id=ADMIN_ID, text=casino_msg, parse_mode=ParseMode.MARKDOWN)
        except Exception as e:
            logger.warning(f"Could not DM admin: {e}")
        await asyncio.sleep(2)
        await restrict_chat(bot, chat_id, restrict=False)
        await bot.send_message(chat_id=chat_id, text="💬 Chat unlocked. GG!")

# ─────────────────────────────────────────────
# /mybets
# ─────────────────────────────────────────────
async def mybets_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    from database import get_conn
    import psycopg2.extras
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT * FROM bets WHERE creator_id = %s OR acceptor_id = %s ORDER BY created_at DESC LIMIT 5", (user.id, user.id))
    bets = cur.fetchall()
    cur.close()
    conn.close()
    if not bets:
        await update.message.reply_text("You have no bets yet. Use /bet to start!")
        return
    text = "📋 *Your Recent Bets:*\n\n"
    for bet in bets:
        bet = dict(bet)
        game = GAME_CONFIG.get(bet["game_type"], {})
        icon = game.get("icon", "🎮")
        emoji_map = {"pending": "🟢", "in_progress": "🔄", "completed": "✅", "cancelled": "❌", "awaiting_payment": "⏳", "awaiting_acceptance": "⏳"}
        status_emoji = emoji_map.get(bet["status"], "❓")
        text += f"{icon} `{bet['bet_id']}` — {bet['amount']} USDT {status_emoji} {bet['status'].replace('_',' ').title()}"
        if bet.get("winner_username"):
            text += f" — 🏆 @{bet['winner_username']}"
        text += "\n\n"
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

# ─────────────────────────────────────────────
# /stats
# ─────────────────────────────────────────────
async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    s = get_user_stats(user.id)
    wins = s.get("wins", 0)
    total = s.get("total_bets", 0)
    wagered = s.get("total_wagered", 0)
    won = s.get("total_won", 0)
    losses = int(total) - int(wins)
    winrate = round((int(wins) / int(total)) * 100, 1) if total else 0
    await update.message.reply_text(
        f"📊 *Your Stats*\n\n"
        f"🎮 Total Bets: {total}\n✅ Wins: {wins}\n❌ Losses: {losses}\n📈 Win Rate: {winrate}%\n\n"
        f"💰 Total Wagered: {wagered} USDT\n🏆 Total Won: {won} USDT\n"
        f"📉 Net P&L: {round(float(won) - float(wagered), 4)} USDT",
        parse_mode=ParseMode.MARKDOWN
    )

# ─────────────────────────────────────────────
# ADMIN — /admin panel
# ─────────────────────────────────────────────
async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Access denied.")
        return
    stats = get_stats()
    session_saved = bool(get_setting("telethon_session"))
    login_status = "✅ Logged in" if session_saved else "❌ Not logged in"
    keyboard = [
        [InlineKeyboardButton("📊 Stats", callback_data="admin:stats"),
         InlineKeyboardButton("📋 Bets", callback_data="admin:bets")],
        [InlineKeyboardButton("⚙️ Settings", callback_data="admin:settings"),
         InlineKeyboardButton("📜 Logs", callback_data="admin:logs")],
        [InlineKeyboardButton("🔧 Maintenance ON", callback_data="admin:maintenance_on"),
         InlineKeyboardButton("🟢 Maintenance OFF", callback_data="admin:maintenance_off")],
        [InlineKeyboardButton("❌ Cancel Active Bets", callback_data="admin:cancel_all")],
        [InlineKeyboardButton("🔑 Casino Account Login", callback_data="admin:login_prompt")]
    ]
    text = (
        f"🔐 *Admin Panel*\n\n"
        f"📊 Total Bets: {stats.get('total_bets', 0)}\n"
        f"✅ Completed: {stats.get('completed_bets', 0)}\n"
        f"🟢 Active: {stats.get('pending_bets', 0)}\n"
        f"💰 Volume: {stats.get('total_volume', 0)} USDT\n"
        f"🏦 Fees: {stats.get('total_fees', 0)} USDT\n\n"
        f"🤖 Casino Account: {login_status}"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not is_admin(query.from_user.id):
        await query.answer("Access denied.", show_alert=True)
        return
    await query.answer()
    action = query.data.split(":")[1]

    if action == "stats":
        stats = get_stats()
        text = (
            f"📊 *Casino Statistics*\n\n"
            f"🎮 Total Bets: {stats.get('total_bets', 0)}\n"
            f"✅ Completed: {stats.get('completed_bets', 0)}\n"
            f"🟢 Pending: {stats.get('pending_bets', 0)}\n"
            f"❌ Cancelled: {stats.get('cancelled_bets', 0)}\n\n"
            f"💰 Volume: {stats.get('total_volume', 0)} USDT\n"
            f"🏦 Fees Earned: {stats.get('total_fees', 0)} USDT"
        )
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("« Back", callback_data="admin:back")]]))

    elif action == "bets":
        bets = get_all_bets(limit=10)
        text = "📋 *Recent Bets*\n\n"
        for bet in bets:
            g = GAME_CONFIG.get(bet["game_type"], {})
            text += f"{g.get('icon','🎮')} `{bet['bet_id']}` {bet['amount']} USDT — {bet['status']}\n"
        await query.edit_message_text(text or "No bets.", parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("« Back", callback_data="admin:back")]]))

    elif action == "settings":
        settings = get_all_settings()
        text = "⚙️ *Settings*\n\n"
        for s in settings:
            if s["key"] != "telethon_session":
                text += f"`{s['key']}` = `{s['value']}`\n"
        text += "\nTo change: /set\\_setting key value"
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("« Back", callback_data="admin:back")]]))

    elif action == "logs":
        logs = get_admin_logs(limit=10)
        text = "📜 *Admin Logs*\n\n"
        for log in logs:
            text += f"• {log['action']}: {log['details'] or ''}\n"
        await query.edit_message_text(text or "No logs.", parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("« Back", callback_data="admin:back")]]))

    elif action == "maintenance_on":
        set_setting("maintenance_mode", "true")
        log_admin_action(query.from_user.id, "maintenance_on")
        await query.answer("✅ Maintenance mode ON", show_alert=True)

    elif action == "maintenance_off":
        set_setting("maintenance_mode", "false")
        log_admin_action(query.from_user.id, "maintenance_off")
        await query.answer("✅ Maintenance mode OFF", show_alert=True)

    elif action == "cancel_all":
        from database import get_conn
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("UPDATE bets SET status = 'cancelled' WHERE status IN ('pending','awaiting_payment','awaiting_acceptance')")
        count = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()
        log_admin_action(query.from_user.id, "cancel_all_bets", f"Cancelled {count} bets")
        await query.answer(f"✅ Cancelled {count} active bets.", show_alert=True)

    elif action == "login_prompt":
        await query.edit_message_text(
            "🔑 *Casino Account Login*\n\n"
            "Use /login to start the login process for the @AdsRewardCasino account.\n\n"
            "I will send an OTP to your registered phone number and ask for it here in the chat.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("« Back", callback_data="admin:back")]])
        )

    elif action == "back":
        stats = get_stats()
        session_saved = bool(get_setting("telethon_session"))
        login_status = "✅ Logged in" if session_saved else "❌ Not logged in"
        keyboard = [
            [InlineKeyboardButton("📊 Stats", callback_data="admin:stats"),
             InlineKeyboardButton("📋 Bets", callback_data="admin:bets")],
            [InlineKeyboardButton("⚙️ Settings", callback_data="admin:settings"),
             InlineKeyboardButton("📜 Logs", callback_data="admin:logs")],
            [InlineKeyboardButton("🔧 Maintenance ON", callback_data="admin:maintenance_on"),
             InlineKeyboardButton("🟢 Maintenance OFF", callback_data="admin:maintenance_off")],
            [InlineKeyboardButton("❌ Cancel Active Bets", callback_data="admin:cancel_all")],
            [InlineKeyboardButton("🔑 Casino Account Login", callback_data="admin:login_prompt")]
        ]
        text = (
            f"🔐 *Admin Panel*\n\n"
            f"📊 Total Bets: {stats.get('total_bets', 0)}\n"
            f"✅ Completed: {stats.get('completed_bets', 0)}\n"
            f"🟢 Active: {stats.get('pending_bets', 0)}\n"
            f"💰 Volume: {stats.get('total_volume', 0)} USDT\n"
            f"🏦 Fees: {stats.get('total_fees', 0)} USDT\n\n"
            f"🤖 Casino Account: {login_status}"
        )
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))

# ─────────────────────────────────────────────
# /login — Telethon login via Telegram DM
# ─────────────────────────────────────────────
async def login_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Access denied.")
        return ConversationHandler.END

    # Check if already logged in
    existing = get_setting("telethon_session")
    if existing:
        try:
            from telethon import TelegramClient
            from telethon.sessions import StringSession
            client = TelegramClient(StringSession(existing), API_ID, API_HASH)
            await client.connect()
            if await client.is_user_authorized():
                me = await client.get_me()
                await client.disconnect()
                await update.message.reply_text(
                    f"✅ *Already logged in!*\n\n"
                    f"Account: @{me.username} ({me.first_name})\n\n"
                    f"To re-login, use /relogin",
                    parse_mode=ParseMode.MARKDOWN
                )
                return ConversationHandler.END
            await client.disconnect()
        except Exception:
            pass

    await update.message.reply_text(
        f"🔑 *Casino Account Login*\n\n"
        f"Sending OTP to: `{PHONE}`\n\n"
        f"⏳ Please wait...",
        parse_mode=ParseMode.MARKDOWN
    )

    try:
        from telethon import TelegramClient
        from telethon.sessions import StringSession
        client = TelegramClient(StringSession(), API_ID, API_HASH)
        await client.connect()
        await client.send_code_request(PHONE)
        _login_clients[update.effective_user.id] = client
        await update.message.reply_text(
            "📱 *OTP Sent!*\n\n"
            "Check your Telegram app for the login code.\n\n"
            "Reply with the code — format: `12345` or `1-2345`\n\n"
            "Type /cancel\\_login to abort.",
            parse_mode=ParseMode.MARKDOWN
        )
        return WAITING_CODE
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to send OTP: {e}")
        return ConversationHandler.END

async def receive_otp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    client = _login_clients.get(user_id)
    if not client:
        await update.message.reply_text("❌ Session expired. Use /login again.")
        return ConversationHandler.END

    code = update.message.text.strip().replace("-", "").replace(" ", "")
    try:
        await client.sign_in(PHONE, code)
    except Exception as e:
        err = str(e).lower()
        if "two" in err or "password" in err or "2fa" in err:
            _login_clients[user_id] = client
            await update.message.reply_text(
                "🔐 *2FA Required*\n\n"
                "Your account has two-factor authentication.\n"
                "Please enter your 2FA password:",
                parse_mode=ParseMode.MARKDOWN
            )
            return WAITING_2FA
        else:
            await update.message.reply_text(f"❌ Invalid code: {e}\n\nTry /login again.")
            _login_clients.pop(user_id, None)
            return ConversationHandler.END

    return await _finish_login(update, client, user_id)

async def receive_2fa(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    client = _login_clients.get(user_id)
    if not client:
        await update.message.reply_text("❌ Session expired. Use /login again.")
        return ConversationHandler.END
    password = update.message.text.strip()
    try:
        await client.sign_in(password=password)
    except Exception as e:
        await update.message.reply_text(f"❌ Wrong password: {e}\n\nTry /login again.")
        _login_clients.pop(user_id, None)
        return ConversationHandler.END
    return await _finish_login(update, client, user_id)

async def _finish_login(update, client, user_id):
    try:
        me = await client.get_me()
        session_string = client.session.save()
        set_setting("telethon_session", session_string)
        log_admin_action(user_id, "telethon_login", f"Logged in as @{me.username}")
        _login_clients.pop(user_id, None)
        await client.disconnect()
        await update.message.reply_text(
            f"✅ *Login Successful!*\n\n"
            f"Casino Account: @{me.username} ({me.first_name})\n\n"
            f"Session saved. The casino userbot is now ready.\n"
            f"Use /admin to manage the casino.",
            parse_mode=ParseMode.MARKDOWN
        )
        return ConversationHandler.END
    except Exception as e:
        await update.message.reply_text(f"❌ Login error: {e}")
        _login_clients.pop(user_id, None)
        return ConversationHandler.END

async def cancel_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    client = _login_clients.pop(user_id, None)
    if client:
        try:
            await client.disconnect()
        except Exception:
            pass
    await update.message.reply_text("❌ Login cancelled.")
    return ConversationHandler.END

async def relogin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    set_setting("telethon_session", "")
    await update.message.reply_text("🔄 Session cleared. Use /login to log in again.")

# ─────────────────────────────────────────────
# Admin utility commands
# ─────────────────────────────────────────────
async def set_setting_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Access denied.")
        return
    if len(context.args) < 2:
        await update.message.reply_text("Usage: /set_setting <key> <value>")
        return
    key = context.args[0]
    value = " ".join(context.args[1:])
    set_setting(key, value)
    log_admin_action(update.effective_user.id, "set_setting", f"{key}={value}")
    await update.message.reply_text(f"✅ `{key}` = `{value}`", parse_mode=ParseMode.MARKDOWN)

async def forcewin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if len(context.args) < 2:
        await update.message.reply_text("Usage: /forcewin <bet_id> <creator|acceptor|tie>")
        return
    bet_id = context.args[0].upper()
    bet = get_bet(bet_id)
    if not bet:
        await update.message.reply_text("❌ Bet not found.")
        return
    update_bet(bet_id, status="completed")
    log_admin_action(update.effective_user.id, "forcewin", f"bet={bet_id}")
    await update.message.reply_text(f"✅ Bet `{bet_id}` force-completed.", parse_mode=ParseMode.MARKDOWN)

async def payout_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin sends payout using the casino account Telethon session."""
    if not is_admin(update.effective_user.id):
        return
    if len(context.args) < 2:
        await update.message.reply_text("Usage: /payout @username amount")
        return
    username = context.args[0].strip("@")
    amount = context.args[1]
    session_str = get_setting("telethon_session")
    if not session_str:
        await update.message.reply_text("❌ Casino account not logged in. Use /login first.")
        return
    try:
        from telethon import TelegramClient
        from telethon.sessions import StringSession
        client = TelegramClient(StringSession(session_str), API_ID, API_HASH)
        await client.connect()
        tip_cmd = f"/tip {amount} usdt @{username}"
        await client.send_message("@cctip_bot", tip_cmd)
        await client.disconnect()
        log_admin_action(update.effective_user.id, "payout", f"{amount} USDT to @{username}")
        await update.message.reply_text(f"✅ Payout sent: *{amount} USDT* → @{username}", parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        await update.message.reply_text(f"❌ Payout failed: {e}")

# ─────────────────────────────────────────────
# Generic message handler
# ─────────────────────────────────────────────
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    handled = await handle_custom_amount(update, context)
    if not handled:
        await detect_tip(update, context)

# ─────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    # Login conversation handler (DM only)
    login_conv = ConversationHandler(
        entry_points=[CommandHandler("login", login_cmd)],
        states={
            WAITING_CODE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_otp)],
            WAITING_2FA:  [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_2fa)],
        },
        fallbacks=[CommandHandler("cancel_login", cancel_login)],
        per_chat=True,
    )

    app.add_handler(login_conv)

    # Commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("bet", bet_cmd))
    app.add_handler(CommandHandler("mybets", mybets_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("cancel", cancel_cmd))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CommandHandler("set_setting", set_setting_cmd))
    app.add_handler(CommandHandler("forcewin", forcewin_cmd))
    app.add_handler(CommandHandler("payout", payout_cmd))
    app.add_handler(CommandHandler("relogin", relogin_cmd))

    # Callbacks
    app.add_handler(CallbackQueryHandler(game_selected,    pattern="^game_select:"))
    app.add_handler(CallbackQueryHandler(amount_selected,  pattern="^amount_select:"))
    app.add_handler(CallbackQueryHandler(amount_custom,    pattern="^amount_custom:"))
    app.add_handler(CallbackQueryHandler(bet_back,         pattern="^bet_back$"))
    app.add_handler(CallbackQueryHandler(cancel_bet_btn,   pattern="^cancel_bet:"))
    app.add_handler(CallbackQueryHandler(accept_bet_btn,   pattern="^accept_bet:"))
    app.add_handler(CallbackQueryHandler(admin_callback,   pattern="^admin:"))

    # Messages
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("🎰 CwalletCasino Bot starting...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)

if __name__ == "__main__":
    main()
