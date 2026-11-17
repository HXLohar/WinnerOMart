"""Offline game rules. Grids are six columns of four cells; coordinates are [column, row]."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import random

import config as C


def make_reel_strips():
    rng = random.Random(20261117)
    strips = []
    for _ in range(6):
        blocks = [[symbol] * length for symbol in C.NORMAL
                  for _ in range(C.SYMBOL_WEIGHTS[symbol]) for length in (4, 5)]
        rng.shuffle(blocks)
        strips.append(tuple(symbol for block in blocks for symbol in block))
    return tuple(strips)


REEL_STRIPS = make_reel_strips()


def amount(value):
    return format(value, 'f')


def line_wins(grid, bet, multipliers=None):
    multipliers = multipliers or {}
    wins = []
    for index, rows in enumerate(C.PAYLINES):
        symbols = [grid[col][row] for col, row in enumerate(rows)]
        symbol = next((s for s in symbols if s != 'W'), 'W')
        if symbol == 'W':
            count, rate = 6, Decimal(100)
            multiplier = max([1, *multipliers.values()])
        elif symbol in C.NORMAL:
            count = 0
            for cell in symbols:
                if cell not in (symbol, 'W'):
                    break
                count += 1
            if count < 3:
                continue
            rate = C.PAYTABLE[symbol][count - 3]
            multiplier = max(1, multipliers.get(symbol, 0))
        else:
            continue
        wins.append({'line': index + 1, 'symbol': symbol, 'count': count,
                     'multiplier': multiplier, 'rate': amount(rate),
                     'amount': amount(bet * rate * multiplier),
                     'cells': [[col, rows[col]] for col in range(count)]})
    return wins


def grow_multipliers(multipliers, wins):
    if any(win['symbol'] == 'W' for win in wins):
        for symbol in C.NORMAL:
            multipliers[symbol] += 25
    else:
        for symbol in C.NORMAL:
            longest = max((win['count'] for win in wins if win['symbol'] == symbol), default=0)
            if longest:
                multipliers[symbol] += C.MULTIPLIER_INCREASE[longest]


class Wheel:
    def __init__(self, main_game=False):
        self.rings = [list(ring) for ring in C.INITIAL_RINGS]
        self.maximums = C.RING_MAX
        self.arrow_caps = C.MAIN_ARROW_CAP if main_game else C.ARROW_CAP
        self.center_step = C.WHEEL_CENTER
        self.center_limit = self.center_step * 4
        self.center = self.center_step

    def snapshot(self):
        return {'rings': deepcopy(self.rings), 'center': self.center,
                'arrow_caps': self.arrow_caps,
                'can_upgrade': self.can_upgrade()}

    def can_upgrade(self):
        return any(value != 'A' and value < maximum
                   for ring, maximum in zip(self.rings, self.maximums) for value in ring)

    def upgrade(self, rng):
        if not self.can_upgrade():
            return []
        changes = []
        for level, ring in enumerate(self.rings):
            maximum, cap = self.maximums[level], self.arrow_caps[level]
            eligible = [i for i, value in enumerate(ring)
                        if value != 'A' and (value < maximum or ring.count('A') < cap)]
            for index in rng.sample(eligible, min(C.UPGRADE_COUNTS[level], len(eligible))):
                old = ring[index]
                arrow = old == maximum or rng.random() < C.ARROW_CHANCE[level]
                ring[index] = 'A' if arrow and ring.count('A') < cap else maximum
                if old != ring[index]:
                    changes.append({'ring': level + 1, 'index': index, 'from': old, 'to': ring[index]})
        if self.center < self.center_limit and rng.random() < .15:
            self.center = min(self.center_limit, self.center + self.center_step)
            changes.append({'center': self.center})
        return changes

    def spin(self, rng):
        path = []
        for level, ring in enumerate(self.rings):
            index = rng.randrange(len(ring))
            value = ring[index]
            path.append({'ring': level + 1, 'index': index, 'value': value})
            if value != 'A':
                return {'path': path, 'multiplier': value}
        return {'path': path, 'multiplier': self.center}


class Game:
    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.balance = Decimal(10000)
        self.bet = Decimal(1)
        self.floor = 0
        self.spins_left = 0
        self.floor_spins_played = 0
        self.floor_spins_total = 0
        self.coins = 0
        self.buffs = []
        self.multipliers = dict.fromkeys(C.NORMAL, 0)
        self.wheel = None
        self.bonus_total = Decimal(0)
        self.last_result = None
        self.testing = False
        self.next_feature = None
        self.next_board = None

    def state(self):
        return {'balance': amount(self.balance), 'bet': amount(self.bet), 'floor': self.floor,
                'floor_name': C.FLOOR_NAMES[self.floor], 'spins_left': self.spins_left,
                'floor_spins_played': self.floor_spins_played,
                'floor_spins_total': self.floor_spins_total,
                'coins': self.coins, 'buffs': self.buffs[:],
                'multipliers': self.multipliers.copy(),
                'wheel': self.wheel.snapshot() if self.wheel else None,
                'bonus_total': amount(self.bonus_total), 'testing': self.testing,
                'next_feature': self.next_feature, 'board_queued': self.next_board is not None,
                'last_result': deepcopy(self.last_result)}

    def set_bet(self, value):
        if self.floor:
            raise ValueError('免費旋轉期間不能更改投注。')
        try:
            bet = Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise ValueError('投注必須是 1–100 的整數。') from None
        if not bet.is_finite() or not 1 <= bet <= 100 or bet != bet.to_integral_value():
            raise ValueError('投注必須是 1–100 的整數。')
        self.bet = bet

    def enter_floor(self, floor):
        self.floor = floor
        self.spins_left = 6 if 'extra_spin' in self.buffs else 5
        self.floor_spins_played = 0
        self.floor_spins_total = self.spins_left
        self.coins = int('head_start' in self.buffs) if floor < 6 else 0
        self.multipliers = dict.fromkeys(C.NORMAL, 0)
        self.wheel = Wheel() if floor in (5, 6) else None

    def start_bonus(self, scatters):
        self.buffs = self.rng.sample(C.BUFFS, scatters - 2)
        self.bonus_total = Decimal(0)
        self.enter_floor(self.rng.choices(range(1, 7), C.INITIAL_FLOOR_WEIGHTS)[0])

    def buy_bonus(self, scatters):
        if type(scatters) is not int or scatters not in C.BONUS_BUY_COSTS:
            raise ValueError('請選擇購買 3、4 或 5 個 Scatter 的免費旋轉。')
        if self.floor:
            raise ValueError('免費旋轉期間不能購買另一個獎勵回合。')
        cost = self.bet * C.BONUS_BUY_COSTS[scatters]
        if self.balance < cost:
            raise ValueError('模擬餘額不足，無法購買此免費旋轉。')
        self.balance -= cost
        self.next_feature = None
        self.next_board = None
        self.start_bonus(scatters)
        # Purchase presentation only: no base-game spin or line award.
        grid = [[C.NORMAL[(2 * col + row) % len(C.NORMAL)] for row in range(4)] for col in range(6)]
        for col in range(1, scatters + 1):
            grid[col][1] = 'S'
        self.last_result = {
            'floor': 0, 'feature': 0, 'purchase': scatters,
            'original': deepcopy(grid), 'revealed': deepcopy(grid), 'grid': grid,
            'coin_cells': [], 'multipliers': {}, 'wins': [], 'line_total': '0', 'total': '0', 'wheel': None,
            'events': [{'type': 'bonus_purchase', 'scatters': scatters, 'cost': amount(cost)},
                       {'type': 'bonus_start', 'floor': self.floor, 'buffs': self.buffs[:]}],
        }
        return self.state()

    def configure_test(self, seed, floor, buffs, feature):
        if type(seed) is not int or not -(2**53 - 1) <= seed <= 2**53 - 1:
            raise ValueError('種子必須是安全範圍內的整數。')
        if type(floor) is not int or floor not in range(7):
            raise ValueError('層級必須是 0–6。')
        if not isinstance(buffs, list) or any(buff not in C.BUFFS for buff in buffs) or len(set(buffs)) != len(buffs):
            raise ValueError('增益選擇無效。')
        if feature is not None and (type(feature) is not int or feature not in range(6)):
            raise ValueError('功能必須是 0–5，或隨機。')
        if floor and feature not in (None, 0):
            raise ValueError('主遊戲功能只能在大廳測試。')
        self.__init__(seed)
        self.testing = True
        self.buffs = buffs[:]
        if floor:
            self.enter_floor(floor)
        else:
            self.next_feature = feature

    def validate_board(self, grid, feature=0):
        if not isinstance(grid, list) or len(grid) != 6 or any(not isinstance(col, list) or len(col) != 4 for col in grid):
            raise ValueError('盤面必須是 6 軸，每軸 4 格。')
        floor = self.floor
        allowed = set((*C.NORMAL, 'W'))
        if not feature:
            allowed.add('S')
        if floor in (2, 6) or feature == 2:
            allowed.add('MYSTERY')
        if (floor in (5, 6) and self.wheel.can_upgrade()) or feature == 5:
            allowed.add('WHEEL_UPGRADE')
        if floor in (4, 6) or feature == 4:
            allowed.difference_update(C.LOW)
        for col, cells in enumerate(grid):
            if any(not isinstance(cell, str) or cell not in allowed for cell in cells):
                raise ValueError('盤面含有此層級不允許的符號。')
            if cells.count('S') > 1 or ('S' in cells and (col == 0 or (floor and col != 5))):
                raise ValueError('Scatter 位置不合法，且每軸最多一個。')
            if 'WHEEL_UPGRADE' in cells and col not in range(1, 5):
                raise ValueError('Wheel Upgrade 只能出現在軸 2–5。')
            if (floor in (1, 6) or feature == 1) and 'W' in cells and any(s in cells for s in ('S', 'WHEEL_UPGRADE')):
                raise ValueError('展開 Wild 不得與 Scatter 或轉盤升級符號同軸。')
        mystery_count = sum(col.count('MYSTERY') for col in grid)
        if floor in (2, 6) or feature == 2:
            minimum = C.MAIN_MYSTERY_RANGE[0] if feature == 2 else C.BONUS_MYSTERY_RANGE[0]
            if not minimum <= mystery_count <= 12:
                raise ValueError(f'此功能必須包含 {minimum}–12 個 Mystery。')
        if feature == 1 and not any('W' in col for col in grid):
            raise ValueError('主遊戲 Wild 功能至少需要一個 Wild。')
        if feature == 5 and sum(col.count('WHEEL_UPGRADE') for col in grid) > 4:
            raise ValueError('主遊戲轉盤最多 4 個升級符號。')

    def queue_board(self, grid):
        if not self.testing:
            raise ValueError('請先啟用測試模式。')
        if not self.floor and self.next_feature is None:
            raise ValueError('注入主遊戲盤面前，請明確指定下一轉功能（可選無功能）。')
        self.validate_board(grid, self.next_feature or 0)
        self.next_board = deepcopy(grid)

    def _generate(self, feature, wheel):
        floor, rng = self.floor, self.rng
        expanding = floor in (1, 6) or feature == 1
        products_only = floor in (4, 6) or feature == 4
        weights = {s: w for s, w in C.SYMBOL_WEIGHTS.items() if not products_only or s not in C.LOW}
        ordinary = [s for s in weights if s != 'W']
        grid = [[None] * 4 for _ in range(6)]
        positions = [(col, row) for col in range(6) for row in range(4)]

        if not feature:
            reels = [5] if floor else range(1, 6)
            chance = C.BONUS_SCATTER_CHANCE if floor else C.BASE_SCATTER_CHANCE
            for col in reels:
                if rng.random() < chance:
                    grid[col][rng.randrange(4)] = 'S'

        if floor in (2, 6) or feature == 2:
            bounds = C.MAIN_MYSTERY_RANGE if feature == 2 else C.BONUS_MYSTERY_RANGE
            available = [(col, row) for col, row in positions if grid[col][row] is None]
            for col, row in rng.sample(available, rng.randint(*bounds)):
                grid[col][row] = 'MYSTERY'

        if wheel and wheel.can_upgrade():
            available = [(col, row) for col, row in positions if col in range(1, 5) and grid[col][row] is None]
            if feature == 5:
                count = rng.choices(range(5), C.MAIN_UPGRADE_WEIGHTS)[0]
                selected = rng.sample(available, count)
            else:
                selected = [pos for pos in available if rng.random() < C.BONUS_UPGRADE_CHANCE]
            for col, row in selected:
                grid[col][row] = 'WHEEL_UPGRADE'

        # Standalone special symbols cannot share a reel with an expanding Wild.
        blocked = {col for col in range(6) if any(s in ('S', 'WHEEL_UPGRADE') for s in grid[col])}
        if feature == 1:
            col, row = rng.choice(positions)
            grid[col][row] = 'W'

        ordinary_weight = sum(weights[s] for s in ordinary)
        for col in range(6):
            strip = [s for s in REEL_STRIPS[col] if s in ordinary]
            stop = rng.randrange(len(strip))
            for row in range(4):
                if grid[col][row] is None:
                    symbol = strip[(stop + row) % len(strip)]
                    # Keep Wild placement independent so expansion odds stay unchanged.
                    grid[col][row] = symbol if expanding and col in blocked else rng.choices(
                        (symbol, 'W'), (ordinary_weight, weights.get('W', 0)))[0]
        return grid

    def _resolve(self, grid, feature, wheel=None):
        rng, floor = self.rng, self.floor
        original = deepcopy(grid)
        events = []
        expanding = floor in (1, 6) or feature == 1
        mysteries = [(col, row) for col in range(6) for row in range(4) if grid[col][row] == 'MYSTERY']
        if mysteries:
            symbols = [s for s in C.NORMAL if floor != 6 or s not in C.LOW]
            symbol = rng.choices(symbols, [C.SYMBOL_WEIGHTS[s] for s in symbols])[0]
            eligible = [(col, row) for col, row in mysteries
                        if not expanding or not any(s in ('S', 'WHEEL_UPGRADE') for s in grid[col])]
            wilds = set()
            if eligible and rng.random() < C.MYSTERY_WILD_CHANCE:
                wilds = set(rng.sample(eligible, rng.randint(1, min(3, len(eligible)))))
            for col, row in mysteries:
                grid[col][row] = 'W' if (col, row) in wilds else symbol
            events.append({'type': 'mystery', 'symbol': symbol, 'count': len(mysteries),
                           'wilds': len(wilds), 'grid': deepcopy(grid)})

        coins = []
        if 1 <= floor <= 5 and self.coins < 5:
            for col in range(6):
                for row in range(4):
                    if rng.random() < C.COIN_CHANCE:
                        coins.append([col, row])
                        if self.coins + len(coins) == 5:
                            break
                if self.coins + len(coins) == 5:
                    break

        if coins:
            self.coins += len(coins)
            events.append({'type': 'coins', 'count': len(coins), 'before': self.coins - len(coins),
                           'total': self.coins, 'cells': deepcopy(coins)})

        upgrades = sum(col.count('WHEEL_UPGRADE') for col in grid)
        for _ in range(upgrades):
            events.append({'type': 'wheel_upgrade', 'changes': wheel.upgrade(rng)})

        revealed = deepcopy(grid)
        if expanding:
            expanded = [col for col in range(6) if 'W' in grid[col]]
            for col in expanded:
                grid[col] = ['W'] * 4
            if expanded:
                events.append({'type': 'wild_expand', 'reels': [col + 1 for col in expanded],
                               'grid': deepcopy(grid)})
        return original, revealed, coins, events

    def _finish_floor(self, events):
        current = self.floor
        if current in (5, 6):
            self._award_wheel(self.wheel, events)
        if current < 6 and self.coins >= 5:
            destinations = {k: v for k, v in C.ELEVATORS[current].items()
                            if k or 'safe_elevator' not in self.buffs}
            destination = self.rng.choices(list(destinations), list(destinations.values()))[0]
            events.append({'type': 'elevator', 'from': current, 'to': destination})
            if destination:
                self.enter_floor(destination)
                return
        events.append({'type': 'bonus_end', 'total': amount(self.bonus_total)})
        self.floor = 0
        self.spins_left = 0
        self.floor_spins_played = 0
        self.floor_spins_total = 0
        self.coins = 0
        self.buffs = []
        self.multipliers = dict.fromkeys(C.NORMAL, 0)
        self.wheel = None

    def _award_wheel(self, wheel, events):
        result = wheel.spin(self.rng)
        payout = self.bet * result['multiplier']
        self.balance += payout
        if self.floor:
            self.bonus_total += payout
        events.append({'type': 'wheel', **result, 'amount': amount(payout), 'wheel': wheel.snapshot()})

    def spin(self):
        if not self.floor and self.balance < self.bet:
            raise ValueError('模擬餘額不足，請重設餘額。')
        floor = self.floor
        feature = 0
        if not floor:
            if self.next_feature is not None:
                feature = self.next_feature
            elif self.rng.random() < C.MAIN_FEATURE_CHANCE:
                feature = self.rng.randint(1, 5)
        wheel = self.wheel if floor in (5, 6) else Wheel(main_game=True) if feature == 5 else None
        grid = deepcopy(self.next_board) if self.next_board is not None else self._generate(feature, wheel)
        self.validate_board(grid, feature)
        self.next_feature = None
        self.next_board = None
        if floor:
            self.spins_left -= 1
            self.floor_spins_played += 1
        else:
            self.balance -= self.bet
        events = [{'type': 'feature', 'feature': feature}] if feature else []
        active_multipliers = self.multipliers if floor in (3, 6) else dict.fromkeys(C.NORMAL, 0)
        if feature == 3:
            selected = self.rng.sample(C.NORMAL, self.rng.randint(3, 6))
            active_multipliers = {s: self.rng.choice(C.MAIN_MULTIPLIERS) if s in selected else 0 for s in C.NORMAL}
            events.append({'type': 'main_multipliers', 'values': active_multipliers.copy()})
        before_multipliers = active_multipliers.copy()
        original, revealed, coin_cells, resolution_events = self._resolve(grid, feature, wheel)
        events.append({'type': 'reels_stop', 'grid': deepcopy(original), 'coin_cells': deepcopy(coin_cells)})
        events.extend(resolution_events)
        round_wheel = wheel.snapshot() if wheel else None
        wins = line_wins(grid, self.bet, active_multipliers)
        line_total = sum((Decimal(win['amount']) for win in wins), Decimal(0))
        self.balance += line_total
        if floor:
            self.bonus_total += line_total
        events.append({'type': 'lines', 'count': len(wins), 'amount': amount(line_total)})
        if floor in (3, 6):
            grow_multipliers(self.multipliers, wins)
            if self.multipliers != before_multipliers:
                events.append({'type': 'multipliers', 'values': self.multipliers.copy()})
        scatters = sum(col.count('S') for col in grid)
        spin_number, spin_total = self.floor_spins_played, self.floor_spins_total
        if floor:
            if scatters:
                extra = scatters * (3 if 'extra_scatter' in self.buffs else 2)
                self.spins_left += extra
                self.floor_spins_total += extra
                spin_total = self.floor_spins_total
                events.append({'type': 'scatter', 'extra': extra})
            if self.spins_left == 0:
                self._finish_floor(events)
        elif feature == 5:
            self._award_wheel(wheel, events)
        elif scatters >= 3:
            self.start_bonus(scatters)
            events.append({'type': 'bonus_start', 'floor': self.floor, 'buffs': self.buffs[:]})
        wheel_total = sum((Decimal(event['amount']) for event in events if event['type'] == 'wheel'), Decimal(0))
        self.last_result = {'floor': floor, 'feature': feature, 'original': original,
                            'spin_number': spin_number, 'spin_total': spin_total,
                            'revealed': revealed, 'grid': grid, 'coin_cells': coin_cells,
                            'multipliers': before_multipliers, 'wins': wins,
                            'line_total': amount(line_total), 'total': amount(line_total + wheel_total),
                            'wheel': round_wheel, 'events': events}
        return self.state()
