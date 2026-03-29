# CwalletCasino — Telegram PvP Casino Bot

## Overview

A full Telegram PvP casino system with a web admin panel.

## Components

### 1. Telegram Bot (`bot/`)
- **bot.py** — Main bot logic using `python-telegram-bot`
- **database.py** — PostgreSQL database layer using psycopg2
- **games.py** — Game configuration and winner determination logic

**Bot username:** @CwalletCasinoBot  
**Casino account:** @AdsRewardCasino  
**Tip bot:** @cctip_bot  
**Admin ID:** 2139807311

**Workflow:** `Telegram Casino Bot` → `cd bot && python3 bot.py`

### 2. Admin Panel (`artifacts/casino-admin/`)
- React + Vite web app with dark casino theme
- Dashboard with real-time stats
- Bet management table with filtering
- Settings editor (house fee, maintenance mode, etc.)
- Admin action logs

**Preview path:** `/casino-admin/`

### 3. API Server (`artifacts/api-server/`)
- Express 5 + TypeScript
- Routes: `/api/bets`, `/api/stats`, `/api/settings`, `/api/logs`
- Serves the admin panel's data

## Stack

- **Bot:** Python 3.11, python-telegram-bot, Telethon, psycopg2
- **Admin Panel:** React + Vite, Tailwind CSS, wouter, React Query
- **API:** Express 5 + TypeScript
- **Database:** PostgreSQL + Drizzle ORM (for Node.js), psycopg2 (for Python)
- **Monorepo:** pnpm workspaces

## Database Tables

- `bets` — All casino bets with full history
- `tip_verifications` — Pending/verified USDT tip records
- `admin_logs` — Admin action history
- `settings` — Configurable casino settings

## Bet Flow

1. User runs `/bet` → picks game + amount
2. Bot shows tip command: `/tip [amount] usdt @AdsRewardCasino`
3. User tips, forwards confirmation from @cctip_bot
4. Bot detects the tip confirmation, marks bet pending, pins it in chat
5. Acceptor clicks "Accept Bet" button, tips the same amount
6. Bot confirms second payment → locks chat, rolls dice for both players
7. Determines winner, sends payout instruction to admin (ID 2139807311)
8. Unlocks chat, posts result

## Games

- 🎲 Dice — highest roll wins (1-6)
- ⚽ Football — highest score wins (1-5)
- 🎰 Slot Machine — highest value wins (1-64)
- 🎯 Darts — highest score wins (1-6)
- 🏀 Basketball — highest score wins (1-5)
- 🎳 Bowling — highest pins wins (1-6)

## Settings (Configurable via Admin Panel)

- `house_fee_percent` — default 5.5%
- `min_bet` — default 0.02 USDT
- `casino_account` — @AdsRewardCasino
- `tip_bot` — @cctip_bot
- `bot_username` — @CwalletCasinoBot
- `maintenance_mode` — true/false

## Environment Variables Required

- `BOT_TOKEN` — Telegram bot token from @BotFather
- `TELEGRAM_API_ID` — From https://my.telegram.org
- `TELEGRAM_API_HASH` — From https://my.telegram.org
- `TELEGRAM_PHONE` — Phone number for @AdsRewardCasino account
- `DATABASE_URL` — PostgreSQL connection string (auto-provisioned)
- `SESSION_SECRET` — Session secret
