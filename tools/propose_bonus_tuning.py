"""Exact 4.5% elevator tradeoff and a finite-vertex optimality certificate.

Run: python -m tools.propose_bonus_tuning
The returned tables are proposals; this module never changes live rules.
"""
from itertools import combinations, product
from math import ceil, floor
import json

import config as C
from tools.bonus_odds import calculate, floor_completion


def safe_elevator_lower_bound(scatters, coin_chance=None):
    """Safe-elevator contribution when every path requires all remaining floors."""
    if type(scatters) is not int or scatters not in (3, 4, 5):
        raise ValueError('Scatter count must be 3, 4 or 5.')
    initial = [weight / sum(C.INITIAL_FLOOR_WEIGHTS) for weight in C.INITIAL_FLOOR_WEIGHTS]
    subsets = list(combinations(C.BUFFS, scatters - 2))
    lower_bound = initial[5]
    for buffs in subsets:
        if 'safe_elevator' in buffs:
            completion = floor_completion(1, buffs, coin_chance)
            lower_bound += sum(initial[f - 1] * completion**(6 - f) for f in range(1, 6)) / len(subsets)
    return lower_bound


def sequential_elevators(failure4):
    return {1: {0: 25, 2: 75}, 2: {0: 25, 3: 75}, 3: {0: 25, 4: 75},
            4: {0: failure4, 5: 100 - failure4}, 5: {0: 0, 6: 100}}


def tradeoff_certificate():
    """A multilinear objective has its maximum at a product-simplex vertex.

    Enumerate all 5×4×3×2×2×2 vertices: successful destinations on floors
    1–4 and survival rates on floors 4–5. Safe elevators use conditional
    success destinations even at zero survival, the limiting extension.
    """
    low = calculate(sequential_elevators(99))
    high = calculate(sequential_elevators(0))
    slope = (high[3]['visits'][6] - low[3]['visits'][6]) / (high[5]['visits'][6] - low[5]['visits'][6])
    initial = [w / sum(C.INITIAL_FLOOR_WEIGHTS) for w in C.INITIAL_FLOOR_WEIGHTS]
    profiles = {s: [(b, floor_completion(1, b)) for b in combinations(C.BUFFS, s - 2)] for s in (3, 5)}
    intercept = float('-inf')
    count = 0
    for d1, d2, d3, d4, survive4, survive5 in product(range(2, 7), range(3, 7), range(4, 7), (5, 6), (0, 1), (0, 1)):
        rates = {}
        for scatters, entries in profiles.items():
            outcomes = []
            for buffs, q in entries:
                visits = initial[:]
                for f, dest in enumerate((d1, d2, d3, d4, 6), 1):
                    survival = 1 if 'safe_elevator' in buffs else .75 if f < 4 else survive4 if f == 4 else survive5
                    visits[dest - 1] += visits[f - 1] * q * survival
                outcomes.append(visits[5])
            rates[scatters] = sum(outcomes) / len(outcomes)
        intercept = max(intercept, rates[3] - slope * rates[5])
        count += 1
    return {'vertices': count, 'slope': slope, 'intercept': intercept,
            'inequality': 'P3(6F) <= slope * P5(6F) + intercept',
            'maximum_3S_if_5S_at_most_35_percent': slope * .35 + intercept,
            'minimum_5S_if_3S_at_least_12_percent': (.12 - intercept) / slope,
            'failure4_for_5S_35': 99 * (high[5]['visits'][6] - .35) / (high[5]['visits'][6] - low[5]['visits'][6]),
            'failure4_for_3S_12': 99 * (high[3]['visits'][6] - .12) / (high[3]['visits'][6] - low[3]['visits'][6])}


def proposal():
    if C.COIN_CHANCE != .045:
        raise ValueError('This tuning certificate is specifically for the agreed 4.5% coin rate.')
    certificate = tradeoff_certificate()
    hard_cap = sequential_elevators(ceil(certificate['failure4_for_5S_35'] * 10000) / 10000)
    preserve_three = sequential_elevators(floor(certificate['failure4_for_3S_12'] * 10000) / 10000)
    strict = sequential_elevators(25)
    strict[4] = {0: 25, 5: 70, 6: 5}
    strict_profiles = calculate(strict)[5]['buff_subsets']
    initial6 = C.INITIAL_FLOOR_WEIGHTS[5] / sum(C.INITIAL_FLOOR_WEIGHTS)
    strict_bound = initial6 + sum((p['visits'][6] - initial6) / len(strict_profiles)
                                 for p in strict_profiles if 'safe_elevator' in p['buffs'])
    return {'applied_to_game': False, 'status': 'joint_targets_infeasible',
            'uniform_coin_chance': C.COIN_CHANCE,
            'targets': {'3S_6F': [.12, .15], '5S_6F_max': .35},
            'assumptions': 'current initial floors, persistent buffs, spin counts and Scatter retriggers; 1F–3F failure fixed at 25%; all upward destinations including 4F→6F tunable',
            'sixth_floor_lower_bounds': {s: safe_elevator_lower_bound(s) for s in (3, 4, 5)},
            'certificate': certificate, 'baseline': calculate(),
            'fixed_4F_success_destination_mix_5S_lower_bound': strict_bound,
            'candidate_elevators': hard_cap, 'candidate': calculate(hard_cap),
            'preserve_3S_elevators': preserve_three, 'preserve_3S': calculate(preserve_three)}


if __name__ == '__main__':
    print(json.dumps(proposal(), ensure_ascii=False, indent=2))
