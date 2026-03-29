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
    ContextTypes, filters
)
from telegram.constants import ParseMode

from database import (
    init_db, get_setting, create_bet, get_bet, update_bet,
    add_tip_verification, verify_tip, log_admin_action,
    get_all_bets, get_stats, get_user_stats, cancel_bet, get_all_settings, set_setting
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
ADMIN_ID = 2139807311
CASINO_ACCOUNT = "@AdsRewardCasino"
TIP_BOT = "@cctip_bot"
PRESET_AMOUNTS = [0.02, 0.05, 0.1]
HOUSE_FEE_PERCENT = 5.5

# Tracks pending dice rolls: bet_id -> list of scores
pending_rolls = {}

def make_bet_id():
    return str(uuid.uuid4())[:8].upper()

def is_admin(user_id):
    return user_id == ADMIN_ID

async def restrict_chat(bot, chat_id, restrict=True):
    """Lock or unlock a group chat"""
    try:
        if restrict:
            perms = ChatPermissions(
                can_send_messages=False,
                can_send_polls=False,
                can_send_other_messages=False,
                can_add_web_page_previews=False,
            )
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
        "/verify \\[bet\\_id\\] — Manually trigger tip verification\n"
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
# Callback: Game selected → Choose amount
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
        f"{game['icon']} *{game['name']}*\n"
        f"_{game['description']}_\n\n"
        f"💰 *Choose bet amount:*",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode=ParseMode.MARKDOWN
    )

async def amount_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    _, game_type, amount_str = query.data.split(":")
    amount = float(amount_str)
    await confirm_bet_creation(query, context, game_type, amount)

async def amount_custom(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    game_type = query.data.split(":")[1]
    context.user_data["awaiting_custom_amount"] = game_type
    await query.edit_message_text(
        f"✏️ Enter custom amount in USDT (minimum 0.02):\n\nType the amount and send it.",
        parse_mode=ParseMode.MARKDOWN
    )

async def bet_back(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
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
    await query.edit_message_text(
        "🎮 *Choose your game:*",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode=ParseMode.MARKDOWN
    )

async def handle_custom_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game_type = context.user_data.get("awaiting_custom_amount")
    if not game_type:
        return

    try:
        amount = float(update.message.text.strip().replace(",", "."))
        if amount < 0.02:
            await update.message.reply_text("❌ Minimum bet is 0.02 USDT. Try again:")
            return
        context.user_data.pop("awaiting_custom_amount", None)
        await confirm_bet_creation_msg(update, context, game_type, amount)
    except ValueError:
        await update.message.reply_text("❌ Invalid amount. Enter a number like: 0.5")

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
        f"📤 *Step 1: Send your tip*\n\n"
        f"Using @cctip\\_bot, send this command:\n"
        f"`{tip_cmd}`\n\n"
        f"Then forward the confirmation message to this chat.\n\n"
        f"⏳ Waiting for your payment..."
    )
    keyboard = [[InlineKeyboardButton("❌ Cancel Bet", callback_data=f"cancel_bet:{bet_id}")]]
    await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))

async def confirm_bet_creation_msg(update, context, game_type, amount):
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
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📤 *Step 1: Send your tip*\n\n"
        f"Using @cctip\\_bot, send this command:\n"
        f"`{tip_cmd}`\n\n"
        f"Then forward the confirmation message to this chat.\n\n"
        f"⏳ Waiting for your payment..."
    )
    keyboard = [[InlineKeyboardButton("❌ Cancel Bet", callback_data=f"cancel_bet:{bet_id}")]]
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))

# ─────────────────────────────────────────────
# Cancel bet button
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

# ─────────────────────────────────────────────
# /cancel command
# ─────────────────────────────────────────────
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
# Detect tip confirmation messages from @cctip_bot
# ─────────────────────────────────────────────
async def detect_tip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg:
        return

    text = msg.text or ""
    caption = msg.caption or ""
    content = text + " " + caption

    # Handle forwarded messages too
    fwd_from = msg.forward_origin if hasattr(msg, 'forward_origin') else None

    # Match cctip_bot tip confirmation format:
    # "USDT +0.02 Im_poorMan" or similar
    # Also detect if it's sent by @cctip_bot or forwarded from it
    is_from_tip_bot = False
    if msg.forward_from and msg.forward_from.username and \
       msg.forward_from.username.lower() == "cctip_bot":
        is_from_tip_bot = True
    if msg.from_user and msg.from_user.username and \
       msg.from_user.username.lower() == "cctip_bot":
        is_from_tip_bot = True

    # Pattern: USDT +amount username
    tip_pattern = re.compile(
        r'USDT\s*\+(\d+\.?\d*)\s+(\w+)',
        re.IGNORECASE
    )
    match = tip_pattern.search(content)

    if not match:
        return

    tip_amount = float(match.group(1))
    tip_sender = match.group(2).lower().strip("@")
    user_id = msg.from_user.id if msg.from_user else None
    chat_id = msg.chat_id

    # Try to match this tip to a pending bet
    await process_tip_confirmation(context.bot, chat_id, user_id, tip_sender, tip_amount, msg)

async def process_tip_confirmation(bot, chat_id, user_id, tip_sender, tip_amount, msg):
    """Match tip to a bet and update its status"""
    from database import get_conn
    import psycopg2.extras

    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    # Find bets waiting for creator payment in this chat
    cur.execute("""
        SELECT * FROM bets 
        WHERE chat_id = %s AND status = 'awaiting_payment'
        AND ABS(amount - %s) < 0.001
        ORDER BY created_at DESC LIMIT 1
    """, (chat_id, tip_amount))
    creator_bet = cur.fetchone()

    # Find bets waiting for acceptor payment in this chat
    cur.execute("""
        SELECT * FROM bets 
        WHERE chat_id = %s AND status = 'awaiting_acceptance'
        AND ABS(amount - %s) < 0.001
        ORDER BY created_at DESC LIMIT 1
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
            f"🏦 House fee: {fee} USDT ({HOUSE_FEE_PERCENT}%)\n\n"
            f"👤 Creator: @{creator_name}\n"
            f"🔍 Status: 🟢 Open — Waiting for opponent\n\n"
            f"📤 *To accept this bet:*\n"
            f"1. Reply to this message with /accept\n"
            f"2. Send: `/tip {bet['amount']} usdt {CASINO_ACCOUNT}`\n"
            f"3. Forward confirmation here"
        )
        keyboard = [[InlineKeyboardButton(f"✅ Accept Bet ({bet['amount']} USDT)", callback_data=f"accept_bet:{bet_id}")]]

        pin_msg = await bot.send_message(
            chat_id=chat_id,
            text=pin_text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

        try:
            await bot.pin_chat_message(chat_id=chat_id, message_id=pin_msg.message_id, disable_notification=True)
        except Exception as e:
            logger.warning(f"Could not pin message: {e}")

        update_bet(bet_id, pinned_message_id=pin_msg.message_id)

        await bot.send_message(
            chat_id=chat_id,
            text=f"✅ Payment confirmed! Bet `{bet_id}` is now *LIVE* and pinned above. Waiting for an opponent!",
            parse_mode=ParseMode.MARKDOWN
        )

    elif acceptor_bet:
        bet = dict(acceptor_bet)
        bet_id = bet["bet_id"]
        acceptor_id = user_id
        acceptor_username = msg.from_user.username or msg.from_user.first_name if msg.from_user else tip_sender

        update_bet(
            bet_id,
            acceptor_id=acceptor_id,
            acceptor_username=acceptor_username,
            status="in_progress",
            accepted_at=datetime.now()
        )

        # Unpin the bet post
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
            f"👤 @{creator_name}\n"
            f"  VS\n"
            f"👤 @{acceptor_username}\n\n"
            f"🎲 *Rolling dice...*"
        )

        await bot.send_message(chat_id=chat_id, text=match_msg, parse_mode=ParseMode.MARKDOWN)

        # Lock the chat
        await restrict_chat(bot, chat_id, restrict=True)

        # Send game dice for creator
        creator_dice_msg = await bot.send_dice(chat_id=chat_id, emoji=game["emoji"])
        creator_score = creator_dice_msg.dice.value
        await asyncio.sleep(3)

        # Send game dice for acceptor
        acceptor_dice_msg = await bot.send_dice(chat_id=chat_id, emoji=game["emoji"])
        acceptor_score = acceptor_dice_msg.dice.value
        await asyncio.sleep(3)

        # Determine winner
        winner = determine_winner(bet["game_type"], creator_score, acceptor_score)
        payout, fee = calculate_payout(bet["amount"])

        if winner == "tie":
            winner_id = None
            winner_username = None
            result_text = (
                f"🤝 *IT'S A TIE!*\n\n"
                f"{game['icon']} @{creator_name}: *{creator_score}*\n"
                f"{game['icon']} @{acceptor_username}: *{acceptor_score}*\n\n"
                f"💸 *Refund: {bet['amount']} USDT to each player*\n\n"
                f"Casino will send refunds shortly."
            )
            refund_instruction = (
                f"🔔 CASINO ACTION REQUIRED:\n"
                f"Bet `{bet_id}` TIE — Send:\n"
                f"/tip {bet['amount']} usdt @{creator_name}\n"
                f"/tip {bet['amount']} usdt @{acceptor_username}"
            )
        else:
            if winner == "creator":
                winner_id = bet["creator_id"]
                winner_username = creator_name
                loser_username = acceptor_username
            else:
                winner_id = acceptor_id
                winner_username = acceptor_username
                loser_username = creator_name

            result_text = (
                f"🏆 *WINNER: @{winner_username}!*\n\n"
                f"{game['icon']} @{creator_name}: *{creator_score}*\n"
                f"{game['icon']} @{acceptor_username}: *{acceptor_score}*\n\n"
                f"💰 Payout: *{payout} USDT*\n"
                f"🏦 House fee: {fee} USDT\n\n"
                f"Casino will send winnings shortly."
            )
            refund_instruction = (
                f"🔔 CASINO ACTION REQUIRED:\n"
                f"Bet `{bet_id}` WON by @{winner_username} — Send:\n"
                f"/tip {payout} usdt @{winner_username}"
            )

        update_bet(
            bet_id,
            status="completed",
            creator_score=creator_score,
            acceptor_score=acceptor_score,
            winner_id=winner_id,
            winner_username=winner_username,
            payout_amount=payout,
            house_fee=fee,
            completed_at=datetime.now()
        )

        await bot.send_message(chat_id=chat_id, text=result_text, parse_mode=ParseMode.MARKDOWN)

        # Send payout instruction to admin/casino (DM)
        try:
            await bot.send_message(chat_id=ADMIN_ID, text=refund_instruction, parse_mode=ParseMode.MARKDOWN)
        except Exception as e:
            logger.warning(f"Could not DM admin: {e}")

        # Unlock the chat
        await asyncio.sleep(2)
        await restrict_chat(bot, chat_id, restrict=False)
        await bot.send_message(chat_id=chat_id, text="💬 Chat is now unlocked. GG!")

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

    # Mark as awaiting acceptance payment
    update_bet(bet_id, status="awaiting_acceptance", acceptor_id=user.id, acceptor_username=acceptor_name)

    game = GAME_CONFIG[bet["game_type"]]
    tip_cmd = f"/tip {bet['amount']} usdt {CASINO_ACCOUNT}"

    text = (
        f"⚔️ *Accepting Bet `{bet_id}`*\n\n"
        f"{game['icon']} Game: *{game['name']}*\n"
        f"💰 Amount: *{bet['amount']} USDT*\n\n"
        f"📤 *Send your payment:*\n\n"
        f"`{tip_cmd}`\n\n"
        f"Forward the confirmation here to start the game!\n\n"
        f"⏳ Waiting for your payment..."
    )
    await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN)

# ─────────────────────────────────────────────
# /mybets
# ─────────────────────────────────────────────
async def mybets_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    from database import get_conn
    import psycopg2.extras

    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT * FROM bets 
        WHERE creator_id = %s OR acceptor_id = %s
        ORDER BY created_at DESC LIMIT 5
    """, (user.id, user.id))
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
        status_emoji = {
            "pending": "🟢", "in_progress": "🔄", "completed": "✅",
            "cancelled": "❌", "awaiting_payment": "⏳", "awaiting_acceptance": "⏳"
        }.get(bet["status"], "❓")

        text += (
            f"{icon} `{bet['bet_id']}` — {bet['amount']} USDT\n"
            f"{status_emoji} {bet['status'].replace('_', ' ').title()}"
        )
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
    losses = total - int(wins)
    winrate = round((int(wins) / int(total)) * 100, 1) if total else 0

    text = (
        f"📊 *Your Stats*\n\n"
        f"🎮 Total Bets: {total}\n"
        f"✅ Wins: {wins}\n"
        f"❌ Losses: {losses}\n"
        f"📈 Win Rate: {winrate}%\n\n"
        f"💰 Total Wagered: {wagered} USDT\n"
        f"🏆 Total Won: {won} USDT\n"
        f"📉 Net P&L: {round(float(won) - float(wagered), 4)} USDT"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

# ─────────────────────────────────────────────
# ADMIN COMMANDS
# ─────────────────────────────────────────────
async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Access denied.")
        return

    stats = get_stats()
    keyboard = [
        [
            InlineKeyboardButton("📊 Stats", callback_data="admin:stats"),
            InlineKeyboardButton("📋 All Bets", callback_data="admin:bets"),
        ],
        [
            InlineKeyboardButton("⚙️ Settings", callback_data="admin:settings"),
            InlineKeyboardButton("📜 Logs", callback_data="admin:logs"),
        ],
        [
            InlineKeyboardButton("🔧 Maintenance ON", callback_data="admin:maintenance_on"),
            InlineKeyboardButton("🟢 Maintenance OFF", callback_data="admin:maintenance_off"),
        ],
        [
            InlineKeyboardButton("❌ Cancel Active Bets", callback_data="admin:cancel_all"),
        ]
    ]

    text = (
        f"🔐 *Admin Panel*\n\n"
        f"📊 Total Bets: {stats.get('total_bets', 0)}\n"
        f"✅ Completed: {stats.get('completed_bets', 0)}\n"
        f"🟢 Active: {stats.get('pending_bets', 0)}\n"
        f"💰 Volume: {stats.get('total_volume', 0)} USDT\n"
        f"🏦 Fees: {stats.get('total_fees', 0)} USDT"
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
            f"💰 Total Volume: {stats.get('total_volume', 0)} USDT\n"
            f"🏦 Total Fees Earned: {stats.get('total_fees', 0)} USDT"
        )
        keyboard = [[InlineKeyboardButton("« Back", callback_data="admin:back")]]
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))

    elif action == "bets":
        bets = get_all_bets(limit=10)
        text = "📋 *Recent Bets*\n\n"
        for bet in bets:
            game = GAME_CONFIG.get(bet["game_type"], {})
            icon = game.get("icon", "🎮")
            text += f"{icon} `{bet['bet_id']}` {bet['amount']} USDT — {bet['status']}\n"
        keyboard = [[InlineKeyboardButton("« Back", callback_data="admin:back")]]
        await query.edit_message_text(text or "No bets found.", parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))

    elif action == "settings":
        settings = get_all_settings()
        text = "⚙️ *Settings*\n\n"
        for s in settings:
            text += f"`{s['key']}` = `{s['value']}`\n"
        text += "\nTo change: /set_setting key value"
        keyboard = [[InlineKeyboardButton("« Back", callback_data="admin:back")]]
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))

    elif action == "logs":
        logs = get_admin_logs(limit=10)
        text = "📜 *Admin Logs*\n\n"
        for log in logs:
            text += f"• {log['action']}: {log['details'] or ''}\n"
        keyboard = [[InlineKeyboardButton("« Back", callback_data="admin:back")]]
        await query.edit_message_text(text or "No logs.", parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))

    elif action == "maintenance_on":
        set_setting("maintenance_mode", "true")
        log_admin_action(query.from_user.id, "maintenance_on")
        await query.answer("Maintenance mode ON", show_alert=True)

    elif action == "maintenance_off":
        set_setting("maintenance_mode", "false")
        log_admin_action(query.from_user.id, "maintenance_off")
        await query.answer("Maintenance mode OFF", show_alert=True)

    elif action == "cancel_all":
        from database import get_conn
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("UPDATE bets SET status = 'cancelled' WHERE status IN ('pending', 'awaiting_payment', 'awaiting_acceptance')")
        count = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()
        log_admin_action(query.from_user.id, "cancel_all_bets", f"Cancelled {count} bets")
        await query.answer(f"Cancelled {count} active bets.", show_alert=True)

    elif action == "back":
        stats = get_stats()
        keyboard = [
            [
                InlineKeyboardButton("📊 Stats", callback_data="admin:stats"),
                InlineKeyboardButton("📋 All Bets", callback_data="admin:bets"),
            ],
            [
                InlineKeyboardButton("⚙️ Settings", callback_data="admin:settings"),
                InlineKeyboardButton("📜 Logs", callback_data="admin:logs"),
            ],
            [
                InlineKeyboardButton("🔧 Maintenance ON", callback_data="admin:maintenance_on"),
                InlineKeyboardButton("🟢 Maintenance OFF", callback_data="admin:maintenance_off"),
            ],
            [InlineKeyboardButton("❌ Cancel Active Bets", callback_data="admin:cancel_all")]
        ]
        text = (
            f"🔐 *Admin Panel*\n\n"
            f"📊 Total Bets: {stats.get('total_bets', 0)}\n"
            f"✅ Completed: {stats.get('completed_bets', 0)}\n"
            f"🟢 Active: {stats.get('pending_bets', 0)}\n"
            f"💰 Volume: {stats.get('total_volume', 0)} USDT\n"
            f"🏦 Fees: {stats.get('total_fees', 0)} USDT"
        )
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(keyboard))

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
    await update.message.reply_text(f"✅ Setting updated: `{key}` = `{value}`", parse_mode=ParseMode.MARKDOWN)

async def broadcast_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Access denied.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /broadcast <message>")
        return
    msg = " ".join(context.args)
    await update.message.reply_text(f"📢 Broadcast sent: {msg}")

async def forcewin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: force complete a bet"""
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Access denied.")
        return
    if len(context.args) < 2:
        await update.message.reply_text("Usage: /forcewin <bet_id> <creator|acceptor|tie>")
        return
    bet_id = context.args[0].upper()
    side = context.args[1].lower()
    bet = get_bet(bet_id)
    if not bet:
        await update.message.reply_text("❌ Bet not found.")
        return
    update_bet(bet_id, status="completed")
    log_admin_action(update.effective_user.id, "forcewin", f"bet={bet_id} side={side}")
    await update.message.reply_text(f"✅ Bet `{bet_id}` force-completed. Side: {side}", parse_mode=ParseMode.MARKDOWN)

# ─────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────
def main():
    init_db()
    
    app = Application.builder().token(BOT_TOKEN).build()

    # User commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("bet", bet_cmd))
    app.add_handler(CommandHandler("mybets", mybets_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("cancel", cancel_cmd))

    # Admin commands
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CommandHandler("set_setting", set_setting_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
    app.add_handler(CommandHandler("forcewin", forcewin_cmd))

    # Callbacks
    app.add_handler(CallbackQueryHandler(game_selected, pattern="^game_select:"))
    app.add_handler(CallbackQueryHandler(amount_selected, pattern="^amount_select:"))
    app.add_handler(CallbackQueryHandler(amount_custom, pattern="^amount_custom:"))
    app.add_handler(CallbackQueryHandler(bet_back, pattern="^bet_back$"))
    app.add_handler(CallbackQueryHandler(cancel_bet_btn, pattern="^cancel_bet:"))
    app.add_handler(CallbackQueryHandler(accept_bet_btn, pattern="^accept_bet:"))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^admin:"))

    # Tip detection — listen to all messages
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        lambda u, c: asyncio.gather(
            handle_custom_amount(u, c),
            detect_tip(u, c)
        )
    ))

    logger.info("🎰 CwalletCasino Bot starting...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
