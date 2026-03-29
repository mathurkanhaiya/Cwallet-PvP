import os
import psycopg2
import psycopg2.extras
from datetime import datetime

DATABASE_URL = os.environ.get("DATABASE_URL")

def get_conn():
    return psycopg2.connect(DATABASE_URL)

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    
    cur.execute("""
        CREATE TABLE IF NOT EXISTS bets (
            id SERIAL PRIMARY KEY,
            bet_id VARCHAR(50) UNIQUE NOT NULL,
            creator_id BIGINT NOT NULL,
            creator_username VARCHAR(100),
            acceptor_id BIGINT,
            acceptor_username VARCHAR(100),
            amount DECIMAL(18,6) NOT NULL,
            game_type VARCHAR(50) NOT NULL,
            status VARCHAR(30) NOT NULL DEFAULT 'pending',
            chat_id BIGINT NOT NULL,
            message_id INTEGER,
            pinned_message_id INTEGER,
            creator_score INTEGER,
            acceptor_score INTEGER,
            winner_id BIGINT,
            winner_username VARCHAR(100),
            payout_amount DECIMAL(18,6),
            house_fee DECIMAL(18,6),
            created_at TIMESTAMP DEFAULT NOW(),
            accepted_at TIMESTAMP,
            completed_at TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS tip_verifications (
            id SERIAL PRIMARY KEY,
            bet_id VARCHAR(50),
            user_id BIGINT NOT NULL,
            amount DECIMAL(18,6) NOT NULL,
            purpose VARCHAR(20) NOT NULL,
            verified BOOLEAN DEFAULT FALSE,
            verified_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS admin_logs (
            id SERIAL PRIMARY KEY,
            admin_id BIGINT NOT NULL,
            action VARCHAR(100) NOT NULL,
            details TEXT,
            created_at TIMESTAMP DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key VARCHAR(100) PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT NOW()
        )
    """)

    # Default settings
    cur.execute("""
        INSERT INTO settings (key, value) VALUES
            ('house_fee_percent', '5.5'),
            ('min_bet', '0.02'),
            ('casino_account', '@AdsRewardCasino'),
            ('tip_bot', '@cctip_bot'),
            ('bot_username', '@CwalletCasinoBot'),
            ('maintenance_mode', 'false')
        ON CONFLICT (key) DO NOTHING
    """)

    conn.commit()
    cur.close()
    conn.close()
    print("Database initialized successfully.")

def get_setting(key):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = %s", (key,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row[0] if row else None

def set_setting(key, value):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO settings (key, value, updated_at) VALUES (%s, %s, NOW())
        ON CONFLICT (key) DO UPDATE SET value = %s, updated_at = NOW()
    """, (key, value, value))
    conn.commit()
    cur.close()
    conn.close()

def create_bet(bet_id, creator_id, creator_username, amount, game_type, chat_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO bets (bet_id, creator_id, creator_username, amount, game_type, chat_id, status)
        VALUES (%s, %s, %s, %s, %s, %s, 'awaiting_payment')
        RETURNING id
    """, (bet_id, creator_id, creator_username, amount, game_type, chat_id))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return row[0]

def get_bet(bet_id):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT * FROM bets WHERE bet_id = %s", (bet_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else None

def get_bet_by_id(db_id):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT * FROM bets WHERE id = %s", (db_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else None

def update_bet(bet_id, **kwargs):
    conn = get_conn()
    cur = conn.cursor()
    sets = ", ".join([f"{k} = %s" for k in kwargs])
    vals = list(kwargs.values()) + [bet_id]
    cur.execute(f"UPDATE bets SET {sets} WHERE bet_id = %s", vals)
    conn.commit()
    cur.close()
    conn.close()

def get_pending_bets(chat_id=None):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    if chat_id:
        cur.execute("SELECT * FROM bets WHERE status = 'pending' AND chat_id = %s ORDER BY created_at DESC", (chat_id,))
    else:
        cur.execute("SELECT * FROM bets WHERE status = 'pending' ORDER BY created_at DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]

def get_all_bets(limit=50, offset=0, status=None):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    if status:
        cur.execute("SELECT * FROM bets WHERE status = %s ORDER BY created_at DESC LIMIT %s OFFSET %s", (status, limit, offset))
    else:
        cur.execute("SELECT * FROM bets ORDER BY created_at DESC LIMIT %s OFFSET %s", (limit, offset))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]

def get_stats():
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT
            COUNT(*) as total_bets,
            COUNT(*) FILTER (WHERE status = 'completed') as completed_bets,
            COUNT(*) FILTER (WHERE status = 'pending') as pending_bets,
            COUNT(*) FILTER (WHERE status = 'cancelled') as cancelled_bets,
            COALESCE(SUM(amount) FILTER (WHERE status = 'completed'), 0) as total_volume,
            COALESCE(SUM(house_fee) FILTER (WHERE status = 'completed'), 0) as total_fees
        FROM bets
    """)
    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else {}

def add_tip_verification(bet_id, user_id, amount, purpose):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO tip_verifications (bet_id, user_id, amount, purpose)
        VALUES (%s, %s, %s, %s)
    """, (bet_id, user_id, amount, purpose))
    conn.commit()
    cur.close()
    conn.close()

def verify_tip(bet_id, user_id, purpose):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        UPDATE tip_verifications SET verified = TRUE, verified_at = NOW()
        WHERE bet_id = %s AND user_id = %s AND purpose = %s AND verified = FALSE
    """, (bet_id, user_id, purpose))
    count = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()
    return count > 0

def log_admin_action(admin_id, action, details=None):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("INSERT INTO admin_logs (admin_id, action, details) VALUES (%s, %s, %s)",
                (admin_id, action, details))
    conn.commit()
    cur.close()
    conn.close()

def get_admin_logs(limit=50):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT * FROM admin_logs ORDER BY created_at DESC LIMIT %s", (limit,))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]

def get_user_stats(user_id):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT
            COUNT(*) FILTER (WHERE creator_id = %s OR acceptor_id = %s) as total_bets,
            COUNT(*) FILTER (WHERE winner_id = %s) as wins,
            COALESCE(SUM(payout_amount) FILTER (WHERE winner_id = %s), 0) as total_won,
            COALESCE(SUM(amount) FILTER (WHERE (creator_id = %s OR acceptor_id = %s) AND status = 'completed'), 0) as total_wagered
        FROM bets WHERE status = 'completed'
    """, (user_id, user_id, user_id, user_id, user_id, user_id))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else {}

def cancel_bet(bet_id, cancelled_by=None):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("UPDATE bets SET status = 'cancelled' WHERE bet_id = %s", (bet_id,))
    conn.commit()
    cur.close()
    conn.close()

def get_all_settings():
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT * FROM settings ORDER BY key")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]
