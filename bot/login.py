"""
Telethon Login Script for @AdsRewardCasino account.

Run this ONCE to authenticate the casino account.
The session string will be saved to the database and used by userbot.py.

Usage:
  python3 bot/login.py
"""

import os
import sys
import asyncio
import psycopg2

API_ID = int(os.environ["TELEGRAM_API_ID"])
API_HASH = os.environ["TELEGRAM_API_HASH"]
PHONE = os.environ["TELEGRAM_PHONE"]
DATABASE_URL = os.environ["DATABASE_URL"]

def save_session(session_string: str):
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO settings (key, value, updated_at) VALUES ('telethon_session', %s, NOW())
        ON CONFLICT (key) DO UPDATE SET value = %s, updated_at = NOW()
    """, (session_string, session_string))
    conn.commit()
    cur.close()
    conn.close()
    print("✅ Session saved to database.")

def get_saved_session():
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cur = conn.cursor()
        cur.execute("SELECT value FROM settings WHERE key = 'telethon_session'")
        row = cur.fetchone()
        cur.close()
        conn.close()
        return row[0] if row else None
    except Exception:
        return None

async def main():
    from telethon import TelegramClient
    from telethon.sessions import StringSession

    print("=" * 50)
    print("  CwalletCasino — Telegram Account Login")
    print("=" * 50)
    print(f"\nLogging in as: {PHONE}")
    print("(This is the @AdsRewardCasino casino account)\n")

    # Check if already logged in
    existing = get_saved_session()
    if existing:
        print("Found existing session. Verifying...")
        try:
            client = TelegramClient(StringSession(existing), API_ID, API_HASH)
            await client.connect()
            if await client.is_user_authorized():
                me = await client.get_me()
                print(f"✅ Already logged in as: @{me.username} ({me.first_name})")
                print("No action needed — session is still valid.")
                await client.disconnect()
                return
            else:
                print("Session expired. Re-logging in...")
        except Exception as e:
            print(f"Session check failed: {e}. Re-logging in...")

    # Fresh login
    client = TelegramClient(StringSession(), API_ID, API_HASH)
    await client.connect()

    print("Sending OTP code to your phone...")
    await client.send_code_request(PHONE)

    print("\n📱 Check your Telegram app for a login code.")
    print("Enter the code below (format: 1-2345 or 12345):\n")
    
    code = input(">>> Code: ").strip().replace("-", "").replace(" ", "")

    try:
        await client.sign_in(PHONE, code)
    except Exception as e:
        if "two" in str(e).lower() or "password" in str(e).lower():
            print("\n🔐 Two-factor authentication is enabled.")
            password = input(">>> 2FA Password: ").strip()
            await client.sign_in(password=password)
        else:
            raise

    me = await client.get_me()
    print(f"\n✅ Logged in successfully as: @{me.username} ({me.first_name})")

    session_string = client.session.save()
    save_session(session_string)

    print("\n🎰 Casino account is ready! You can now start the userbot.")
    print("The session is saved — you won't need to log in again.\n")

    await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
