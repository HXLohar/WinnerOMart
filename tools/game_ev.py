"""Analytic gross payouts in base bets for main-game features and wheel upgrades.

Run: python -m tools.game_ev
No game settings are modified. The wheel DP covers exactly 0–8 upgrades.
"""
from collections import defaultdict
from functools import lru_cache
from math import comb, prod
import json

import config as C
from engine import Wheel


def line_ev(distributions, multipliers=None, wild_multiplier=1):
    """One left-to-right payline, including leading Wilds and all-Wild exception."""
    multipliers = multipliers or {}
    result = 100 * prod(column.get('W', 0) for column in distributions) * wild_multiplier
    for symbol in C.NORMAL:
        matching = wilds = 1.0
        for index, column in enumerate(distributions):
            matching *= column.get(symbol, 0) + column.get('W', 0)
            wilds *= column.get('W', 0)
            length = index + 1
            if length >= 3:
                stop = 1 if length == 6 else 1 - distributions[length].get(symbol, 0) - distributions[length].get('W', 0)
                result += (matching - wilds) * stop * float(C.PAYTABLE[symbol][length - 3]) * multipliers.get(symbol, 1)
    return result


def wheel_state_ev(wheel):
    """Exact fair-wheel payout for one fixed layout, no prize sampling."""
    value = float(wheel.center)
    for ring in reversed(wheel.rings):
        value = (sum(prize for prize in ring if prize != 'A') + ring.count('A') * value) / len(ring)
    return value


@lru_cache(maxsize=None)
def ring_transition(ring_index, arrows, maximums, untouched, cap=None):
    """Upgrade ordered sampling without replacement, honoring the Arrow cap.

    Untouched prizes are exchangeable because selection ignores their values.
    Track their count; their conditional expected sum remains count × initial mean.
    """
    cap = C.ARROW_CAP[ring_index] if cap is None else cap
    chance = C.ARROW_CHANCE[ring_index]
    pool_max = maximums if arrows < cap else 0
    selected = min(C.UPGRADE_COUNTS[ring_index], pool_max + untouched)
    states = {(pool_max, untouched, arrows, maximums, untouched): 1.0}
    for _ in range(selected):
        following = defaultdict(float)
        for (remaining_max, remaining_low, a, m, u), probability in states.items():
            available = remaining_max + remaining_low
            if remaining_max:
                convert = a < cap
                key = (remaining_max - 1, remaining_low, a + int(convert), m - int(convert), u)
                following[key] += probability * remaining_max / available
            if remaining_low:
                arrow_chance = chance if a < cap else 0
                following[(remaining_max, remaining_low - 1, a + 1, m, u - 1)] += probability * remaining_low / available * arrow_chance
                following[(remaining_max, remaining_low - 1, a, m + 1, u - 1)] += probability * remaining_low / available * (1 - arrow_chance)
        states = {key: p for key, p in following.items() if p}
    outcomes = defaultdict(float)
    for (_, _, a, m, u), probability in states.items():
        outcomes[(a, m, u)] += probability
    return tuple(outcomes.items())


def wheel_upgrade_evs(max_upgrades=8, main_game=False):
    if type(max_upgrades) is not int or not 0 <= max_upgrades <= 8:
        raise ValueError('The exact wheel calculation supports 0–8 upgrades.')
    initial = Wheel(main_game=main_game)
    last_untouched = sum(value != 'A' and value < initial.maximums[3] for value in initial.rings[3])
    if last_untouched < max_upgrades * C.UPGRADE_COUNTS[3]:
        raise ValueError('This layout could globally saturate early; the independent-ring calculation does not apply.')
    distributions, original_means = [], []
    for index, ring in enumerate(initial.rings):
        lower = [value for value in ring if value != 'A' and value < initial.maximums[index]]
        distributions.append({(ring.count('A'), ring.count(initial.maximums[index]), len(lower)): 1.0})
        original_means.append(sum(lower) / len(lower) if lower else 0)
    results = []
    for upgrades in range(max_upgrades + 1):
        # Every requested upgrade is active through 8: ring 4 has eight original
        # below-maximum positions and can change at most one of them per upgrade.
        center = sum(comb(upgrades, hits) * .15**hits * .85**(upgrades - hits)
                     * min(initial.center_limit, initial.center + initial.center_step * hits) for hits in range(upgrades + 1))
        expected = center
        for index in reversed(range(4)):
            denominator = len(initial.rings[index])
            direct = sum(probability * (m * initial.maximums[index] + u * original_means[index]) / denominator
                         for (a, m, u), probability in distributions[index].items())
            arrow = sum(probability * a / denominator for (a, m, u), probability in distributions[index].items())
            expected = direct + arrow * expected
        results.append({'upgrades': upgrades, 'gross_ev': expected, 'center_ev': center})
        if upgrades < max_upgrades:
            for index, distribution in enumerate(distributions):
                following = defaultdict(float)
                for state, probability in distribution.items():
                    for destination, weight in ring_transition(index, *state, cap=initial.arrow_caps[index]):
                        following[destination] += probability * weight
                assert abs(sum(following.values()) - 1) < 1e-10
                distributions[index] = dict(following)
    return results


def expected_maximum(values, count):
    values = sorted(values)
    return sum(value * (((index + 1) / len(values))**count - (index / len(values))**count)
               for index, value in enumerate(values))


def _comb(n, k):
    return comb(n, k) if 0 <= k <= n else 0


def mystery_line_ev(base):
    ordinary_total = sum(C.SYMBOL_WEIGHTS[s] for s in C.NORMAL)
    total = 0.0
    low, high = C.MAIN_MYSTERY_RANGE
    for count in range(low, high + 1):
        for mask in range(64):
            in_line = mask.bit_count()
            position_probability = _comb(18, count - in_line) / comb(24, count)
            if not position_probability:
                continue
            wild_mask = mask
            while True:
                wild_count = wild_mask.bit_count()
                if wild_count <= 3:
                    conversions = min(3, count)
                    probability = 1 - C.MYSTERY_WILD_CHANCE if not wild_mask else 0.0
                    probability += C.MYSTERY_WILD_CHANCE / conversions * sum(
                        _comb(count - in_line, picked - wild_count) / comb(count, picked)
                        for picked in range(1, conversions + 1))
                    if probability:
                        for symbol in C.NORMAL:
                            columns = [{('W' if wild_mask & (1 << col) else symbol): 1.0}
                                       if mask & (1 << col) else base for col in range(6)]
                            total += position_probability * probability * C.SYMBOL_WEIGHTS[symbol] / ordinary_total * line_ev(columns)
                if wild_mask == 0:
                    break
                wild_mask = (wild_mask - 1) & mask
    return total / (high - low + 1)


def main_feature_evs(wheel_table=None):
    total_weight = sum(C.SYMBOL_WEIGHTS.values())
    base = {symbol: weight / total_weight for symbol, weight in C.SYMBOL_WEIGHTS.items()}
    lines = len(C.PAYLINES)
    wild_chance = 1 - (1 - base['W'])**4
    expanded = {s: (1 - wild_chance) * base[s] / (1 - base['W']) for s in C.NORMAL}
    expanded['W'] = wild_chance
    expansion_ev = sum(line_ev([{'W': 1} if col == forced else expanded for col in range(6)])
                       for forced in range(6)) / 6 * lines
    mystery_ev = mystery_line_ev(base) * lines
    selected_chance = sum(range(3, 7)) / 4 / len(C.NORMAL)
    average_multiplier = (1 - selected_chance) + selected_chance * sum(C.MAIN_MULTIPLIERS) / len(C.MAIN_MULTIPLIERS)
    average_wild_multiplier = sum(expected_maximum(C.MAIN_MULTIPLIERS, count) for count in range(3, 7)) / 4
    multiplier_ev = lines * line_ev([base] * 6, dict.fromkeys(C.NORMAL, average_multiplier), average_wild_multiplier)
    products = {symbol: weight for symbol, weight in C.SYMBOL_WEIGHTS.items() if symbol not in C.LOW}
    products = {symbol: weight / sum(products.values()) for symbol, weight in products.items()}
    products_ev = lines * line_ev([products] * 6)
    wheel_table = wheel_upgrade_evs(main_game=True) if wheel_table is None else wheel_table
    wheel_lines = wheel_award = 0.0
    for count, weight in enumerate(C.MAIN_UPGRADE_WEIGHTS):
        probability = weight / sum(C.MAIN_UPGRADE_WEIGHTS)
        conditional_line = 0.0
        for mask in range(16):
            blocked = mask.bit_count()
            placement = _comb(12, count - blocked) / comb(16, count)
            if placement:
                columns = [base] + [{'WHEEL_UPGRADE': 1} if mask & (1 << col) else base for col in range(4)] + [base]
                conditional_line += placement * line_ev(columns)
        wheel_lines += probability * conditional_line * lines
        wheel_award += probability * wheel_table[count]['gross_ev']
    values = [expansion_ev, mystery_ev, multiplier_ev, products_ev, wheel_lines + wheel_award]
    return {index: {'gross_ev': value, 'net_ev': value - 1,
                    'line_ev': wheel_lines if index == 5 else value,
                    'wheel_ev': wheel_award if index == 5 else 0.0,
                    'unconditional_gross_contribution': value * C.MAIN_FEATURE_CHANCE / 5}
            for index, value in enumerate(values, 1)}


def calculate():
    wheel = wheel_upgrade_evs()
    main_wheel = wheel_upgrade_evs(main_game=True)
    return {'unit': 'base bet = total stake across all 20 lines',
            'method': 'analytic line expectation and finite-state wheel dynamic programming',
            'conditional_on': 'one main-game feature already selected; no Scatter or Coin',
            'main_features': main_feature_evs(main_wheel), 'wheel': wheel, 'main_wheel': main_wheel}


if __name__ == '__main__':
    print(json.dumps(calculate(), ensure_ascii=False, indent=2))
