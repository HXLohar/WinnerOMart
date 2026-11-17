"""Prototype rules. Weights without a percentage sign are relative weights."""
from decimal import Decimal

NORMAL = ('H1', 'M1', 'M2', 'M3', 'M4', 'L1', 'L2', 'L3', 'L4')
LOW = NORMAL[5:]
SPECIAL = ('W', 'S', 'MYSTERY', 'WHEEL_UPGRADE')
PAYTABLE = {
    'H1': ('1.5', '5', '25', '100'),
    'M1': ('0.6', '2', '6', '20'),
    'M2': ('0.5', '1.6', '5', '15'),
    'M3': ('0.4', '1.2', '3.5', '10'),
    'M4': ('0.3', '1', '2.5', '6'),
    'L1': ('0.2', '0.4', '0.8', '2'),
    'L2': ('0.2', '0.4', '0.8', '2'),
    'L3': ('0.1', '0.3', '0.6', '1.2'),
    'L4': ('0.1', '0.3', '0.6', '1.2'),
}
PAYTABLE = {symbol: tuple(map(Decimal, pays)) for symbol, pays in PAYTABLE.items()}
PAYLINES = tuple(tuple(int(row) - 1 for row in line) for line in (
    '222222', '333333', '111111', '444444',
    '123321', '234432', '321123', '432234',
    '233332', '344443', '122221', '211112',
    '322223', '433334', '112211', '223322',
    '334433', '221122', '332233', '443344',
))
SYMBOL_WEIGHTS = dict(zip((*NORMAL, 'W'), (2, 5, 6, 7, 8, 12, 12, 14, 14, 3)))
BUFFS = ('extra_spin', 'safe_elevator', 'head_start', 'extra_scatter')
BUFF_NAMES = dict(zip(BUFFS, ('每層 6 轉', '電梯不故障', '每層起始 1 金幣', 'Scatter +3 轉')))
FLOOR_NAMES = ('大廳', 'Wild 展開', '神秘貨架', '倍數促銷', '精品專區', '幸運轉盤', '終極賣場')
INITIAL_FLOOR_WEIGHTS = (81, 15, 2.7, 1.1, .19, .01)
ELEVATORS = {
    1: {0: 25, 2: 68, 3: 5.5, 4: 1.25, 5: .23, 6: .02},
    2: {0: 25, 3: 67, 4: 6, 5: 1.85, 6: .15},
    3: {0: 25, 4: 65.5, 5: 8, 6: 1.5},
    4: {0: 25, 5: 70, 6: 5},
    5: {0: 30, 6: 70},
}
INITIAL_RINGS = (
    ('A', 'A', 'A', 'A', 'A', 14, 12, 10, 8, 6, 6, 4, 4, 4, 2, 2),
    ('A', 'A', 'A', 50, 46, 44, 40, 36, 34, 30, 26, 24, 24, 22, 22, 20),
    ('A', 'A', 200, 180, 160, 150, 130, 120, 100, 90, 80, 80, 70, 60, 50, 50),
    ('A', 800, 660, 540, 460, 400, 360, 340, 300, 260),
)
RING_MAX = (14, 50, 200, 800)
WHEEL_CENTER = 1600  # Also the center increment; cap is four times this value.
MAIN_INITIAL_RINGS = tuple(tuple('A' if value == 'A' else (value * 4 + 2) // 5
                                for value in ring) for ring in INITIAL_RINGS)
MAIN_RING_MAX = tuple(max(value for value in ring if value != 'A') for ring in MAIN_INITIAL_RINGS)
MAIN_WHEEL_CENTER = 1280
ARROW_CAP = (16, 12, 6, 3)
UPGRADE_COUNTS = (5, 3, 2, 1)
ARROW_CHANCE = (.85, .70, 30 / 90, .10)
MULTIPLIER_INCREASE = {3: 5, 4: 10, 5: 15, 6: 25}
MAIN_MULTIPLIERS = (5, 10, 15, 25, 30, 50, 100)
BONUS_BUY_COSTS = {3: 100, 4: 250, 5: 650}  # Total cost in base bets; no extra spin charge.

# shortcut: provisional generation rates are not RTP-calibrated; replace after math balancing.
MAIN_FEATURE_CHANCE = .01  # Five equally likely features: .002 each.
BASE_SCATTER_CHANCE = .08  # Per eligible reel; at most one scatter per reel.
BONUS_SCATTER_CHANCE = .03  # Per spin, exactly one scatter on reel 6 if selected.
COIN_CHANCE = .045
BONUS_UPGRADE_CHANCE = .02  # Per eligible cell on reels 2–5.
MYSTERY_WILD_CHANCE = .05  # Per spin; convert a random 1–3 eligible mysteries.
BONUS_MYSTERY_RANGE = (4, 12)
MAIN_MYSTERY_RANGE = (6, 12)
MAIN_UPGRADE_WEIGHTS = (59, 40, .8, .15, .05)  # Exactly 0/1/2/3/4 symbols.
