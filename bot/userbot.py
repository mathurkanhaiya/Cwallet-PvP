"""
Telethon Userbot for @AdsRewardCasino account.

This runs as the casino account and:
1. Monitors incoming tips from @cctip_bot
2. Sends payout tips to winners automatically (optional)
3. Forwards tip confirmations to the main bot

Requires login.py to have been run first to save the session.
"""

import os
import re
import asyncio
import logging
import psycopg2
import psycopg2.extras
from datetime import datetime

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

API_ID = int(os.environ["TELEGRAM_API_ID"])
API_HASH = os.environ["TELEGRAM_API_HASH"]
DATABASE_URL = os.environ["DATABASE_URL"]
BOT_TOKEN = os.environ["BOT_TOKEN"]

def get_session():
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = 'telethon_session'")
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row[0] if row else None

def get_pending_verification(amount, purpose):
    """Find an unverified tip record matching this amount and purpose."""
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT tv.*, b.creator_id, b.acceptor_id, b.creator_username, 
               b.acceptor_username, b.game_type, b.chat_id, b.status as bet_status
        FROM tip_verifications tv
        JOIN bets b ON tv.bet_id = b.bet_id
        WHERE tv.verified = FALSE 
          AND ABS(tv.amount - %s) < 0.001
          AND tv.purpose = %s
        ORDER BY tv.created_at DESC LIMIT 1
    """, (amount, purpose))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else None

def mark_verified(tip_id):
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor()
    cur.execute("""
        UPDATE tip_verifications SET verified = TRUE, verified_at = NOW()
        WHERE id = %s
    """, (tip_id,))
    conn.commit()
    cur.close()
    conn.close()

async def send_payout(client, username, amount):
    """Send a payout tip from the casino account to a winner."""
    try:
        tip_cmd = f"/tip {amount} usdt @{username}"
        await client.send_message("@cctip_bot", tip_cmd)
        logger.info(f"Sent payout: {amount} USDT to @{username}")
        return True
    except Exception as e:
        logger.error(f"Failed to send payout to {username}: {e}")
        return False

async def main():
    from telethon import TelegramClient, events
    from telethon.sessions import StringSession

    session_str = get_session()
    if not session_str:
        print("❌ No session found. Run 'python3 bot/login.py' first.")
        return

    client = TelegramClient(StringSession(session_str), API_ID, API_HASH)
    await client.start()

    me = await client.get_me()
    logger.info(f"🎰 Casino userbot started as: @{me.username} ({me.first_name})")

    @client.on(events.NewMessage(from_users=["cctip_bot"]))
    async def handle_cctip_message(event):
        """
        Monitor messages from @cctip_bot for incoming tip notifications.
        Format: "USDT +0.02 SenderUsername"
        """
        text = event.raw_text or ""
        logger.info(f"Message from cctip_bot: {text[:100]}")

        # Parse tip notification
        # cctip_bot sends to casino account: "USDT +0.05 username"
        tip_pattern = re.compile(
            r'USDT\s*\+(\d+\.?\d*)\s+(\w+)',
            re.IGNORECASE
        )
        match = tip_pattern.search(text)
        if not match:
            return

        amount = float(match.group(1))
        sender_username = match.group(2)
        logger.info(f"Received tip: {amount} USDT from @{sender_username}")

        # Check if this matches a bet creation
        create_match = get_pending_verification(amount, "create")
        if create_match:
            mark_verified(create_match["id"])
            logger.info(f"Verified CREATE tip for bet {create_match['bet_id']}")

            # Signal the main bot by forwarding confirmation to the bet chat
            try:
                import telegram
                bot = telegram.Bot(token=BOT_TOKEN)
                confirmation_text = f"USDT +{amount} {sender_username}\n[Casino verified ✅]"
                await bot.send_message(
                    chat_id=create_match["chat_id"],
                    text=confirmation_text
                )
            except Exception as e:
                logger.error(f"Failed to notify main bot: {e}")
            return

        # Check if this matches a bet acceptance
        accept_match = get_pending_verification(amount, "accept")
        if accept_match:
            mark_verified(accept_match["id"])
            logger.info(f"Verified ACCEPT tip for bet {accept_match['bet_id']}")

            try:
                import telegram
                bot = telegram.Bot(token=BOT_TOKEN)
                confirmation_text = f"USDT +{amount} {sender_username}\n[Casino verified ✅]"
                await bot.send_message(
                    chat_id=accept_match["chat_id"],
                    text=confirmation_text
                )
            except Exception as e:
                logger.error(f"Failed to notify main bot: {e}")

    @client.on(events.NewMessage(pattern=r'/payout (\S+) (\d+\.?\d*)'))
    async def handle_payout_cmd(event):
        """Admin can DM the userbot: /payout username amount"""
        sender = await event.get_sender()
        # Only admin can trigger payouts
        if sender.id != 2139807311:
            return
        
        username = event.pattern_match.group(1).strip("@")
        amount = event.pattern_match.group(2)
        
        success = await send_payout(client, username, amount)
        if success:
            await event.reply(f"✅ Payout sent: {amount} USDT → @{username}")
        else:
            await event.reply(f"❌ Payout failed to @{username}")

    @client.on(events.NewMessage(pattern=r'/status'))
    async def handle_status(event):
        sender = await event.get_sender()
        if sender.id != 2139807311:
            return
        
        conn = psycopg2.connect(DATABASE_URL)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM bets WHERE status = 'pending'")
        pending = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM bets WHERE status = 'completed'")
        completed = cur.fetchone()[0]
        cur.close()
        conn.close()
        
        await event.reply(
            f"🎰 Casino Userbot Status\n\n"
            f"Account: @{me.username}\n"
            f"Pending bets: {pending}\n"
            f"Completed bets: {completed}\n"
            f"Status: ✅ Active"
        )

    logger.info("🎰 Userbot listening for tips from @cctip_bot...")
    await client.run_until_disconnected()

if __name__ == "__main__":
    asyncio.run(main())
