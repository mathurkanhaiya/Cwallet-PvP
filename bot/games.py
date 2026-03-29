import random

# Telegram dice emoji types and their value ranges
GAME_CONFIG = {
    "dice": {
        "emoji": "🎲",
        "name": "Dice",
        "min": 1,
        "max": 6,
        "description": "Highest number wins. Tie = refund.",
        "icon": "🎲"
    },
    "football": {
        "emoji": "⚽",
        "name": "Football",
        "min": 1,
        "max": 5,
        "description": "Score a goal (4-5) to win. Tie = refund.",
        "icon": "⚽"
    },
    "slot": {
        "emoji": "🎰",
        "name": "Slot Machine",
        "min": 1,
        "max": 64,
        "description": "Highest slot value wins. Jackpot=64. Tie = refund.",
        "icon": "🎰"
    },
    "darts": {
        "emoji": "🎯",
        "name": "Darts",
        "min": 1,
        "max": 6,
        "description": "Bullseye (6) wins. Highest score wins. Tie = refund.",
        "icon": "🎯"
    },
    "basketball": {
        "emoji": "🏀",
        "name": "Basketball",
        "min": 1,
        "max": 5,
        "description": "Make the shot (4-5) to win. Tie = refund.",
        "icon": "🏀"
    },
    "bowling": {
        "emoji": "🎳",
        "name": "Bowling",
        "min": 1,
        "max": 6,
        "description": "Strike (6) wins. Highest pins wins. Tie = refund.",
        "icon": "🎳"
    }
}

def get_game_emoji(game_type):
    config = GAME_CONFIG.get(game_type)
    return config["emoji"] if config else "🎲"

def get_game_name(game_type):
    config = GAME_CONFIG.get(game_type)
    return config["name"] if config else "Unknown Game"

def get_all_games():
    return GAME_CONFIG

def determine_winner(game_type, creator_score, acceptor_score):
    """
    Returns: 'creator', 'acceptor', or 'tie'
    """
    if creator_score == acceptor_score:
        return "tie"
    elif creator_score > acceptor_score:
        return "creator"
    else:
        return "acceptor"

def calculate_payout(amount, house_fee_percent=5.5):
    """
    Total pool = amount * 2 (both sides paid in)
    Winner gets pool minus house fee
    """
    pool = float(amount) * 2
    fee = pool * (float(house_fee_percent) / 100)
    payout = pool - fee
    return round(payout, 6), round(fee, 6)

def format_game_result(game_type, creator_name, acceptor_name, creator_score, acceptor_score, winner):
    emoji = get_game_emoji(game_type)
    name = get_game_name(game_type)
    
    lines = [
        f"🎮 **{name} Result**",
        f"",
        f"{emoji} {creator_name}: **{creator_score}**",
        f"{emoji} {acceptor_name}: **{acceptor_score}**",
        f"",
    ]
    
    if winner == "tie":
        lines.append("🤝 **TIE! Both players will be refunded.**")
    elif winner == "creator":
        lines.append(f"🏆 **{creator_name} WINS!**")
    else:
        lines.append(f"🏆 **{acceptor_name} WINS!**")
    
    return "\n".join(lines)
