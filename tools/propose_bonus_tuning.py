"""Exact 3.75% elevator tradeoff with skipping and convex-hull certificates.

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


def jump_elevators(skip_five):
    direct = {f: C.ELEVATORS[f][6] for f in range(1, 5)}
    return {1: {0: 20, 2: 80 - direct[1] - skip_five, 5: skip_five, 6: direct[1]},
            2: {0: 20, 3: 80 - direct[2], 6: direct[2]},
            3: {0: 20, 4: 80 - direct[3], 6: direct[3]},
            4: {0: 0, 5: 100 - direct[4], 6: direct[4]}, 5: {0: 0, 6: 100}}


def upper_hull(points):
    hull = []
    for x, y in sorted(points, key=lambda p: (p[0], -p[1])):
        if hull and abs(x - hull[-1][0]) < 1e-14:
            continue
        while len(hull) >= 2:
            a, b = hull[-2:]
            cross = (b[0] - a[0]) * (y - b[1]) - (b[1] - a[1]) * (x - b[0])
            if cross < -1e-15:
                break
            hull.pop()
        hull.append((x, y))
    return hull


def tradeoff_certificate():
    """Bound all policies by two product-simplex vertex convex hulls.

    Bisect the 1F destination simplex along its 2F/6F edge. Together the
    two child simplexes cover it; each has 3,840 product vertices, including
    independent 20%/25% failure endpoints on floors 1–3. Multiaffine
    payoff images lie in their vertex convex hulls. These are outer bounds;
    the candidate is close to them but is not certified as the exact optimum.
    """
    profiles = {s: [(b, floor_completion(1, b)) for b in combinations(C.BUFFS, s - 2)] for s in (3, 5)}
    initial = [w / sum(C.INITIAL_FLOOR_WEIGHTS) for w in C.INITIAL_FLOOR_WEIGHTS]
    basis = [tuple(int(i == j) for j in range(5)) for i in range(5)]
    midpoint = (.5, 0, 0, 0, .5)
    bounds = []
    for replaced in (0, 4):
        first_vertices = basis[:]
        first_vertices[replaced] = midpoint
        points = []
        for first, d2, d3, d4, t4, t5, t1, t2, t3 in product(first_vertices, range(3, 7), range(4, 7), (5, 6), (0, 1), (0, 1), (.75, .8), (.75, .8), (.75, .8)):
            rates = {}
            for scatters, entries in profiles.items():
                outcomes = []
                for buffs, q in entries:
                    visits = initial[:]
                    safe = 'safe_elevator' in buffs
                    for destination, weight in enumerate(first, 2):
                        visits[destination - 1] += visits[0] * q * (1 if safe else t1) * weight
                    for f, destination in enumerate((d2, d3, d4, 6), 2):
                        survival = 1 if safe else t2 if f == 2 else t3 if f == 3 else t4 if f == 4 else t5
                        visits[destination - 1] += visits[f - 1] * q * survival
                    outcomes.append(visits[5])
                rates[scatters] = sum(outcomes) / len(outcomes)
            points.append((rates[5], rates[3]))
        hull = upper_hull(points)
        feasible3 = [y for x, y in hull if x <= .25]
        feasible5 = [x for x, y in hull if y >= .08]
        for a, b in zip(hull, hull[1:]):
            if a[0] <= .25 <= b[0]:
                feasible3.append(a[1] + (.25 - a[0]) * (b[1] - a[1]) / (b[0] - a[0]))
            if min(a[1], b[1]) <= .08 <= max(a[1], b[1]) and a[1] != b[1]:
                feasible5.append(a[0] + (.08 - a[1]) * (b[0] - a[0]) / (b[1] - a[1]))
        bounds.append({'replaced_destination': replaced + 2, 'vertices': len(points),
                       'maximum_3S_if_5S_at_most_25_percent': max(feasible3),
                       'minimum_5S_if_3S_at_least_8_percent': min(feasible5)})
    return {'vertices': sum(b['vertices'] for b in bounds), 'simplex_partition_bounds': bounds,
            'maximum_3S_if_5S_at_most_25_percent': max(b['maximum_3S_if_5S_at_most_25_percent'] for b in bounds),
            'minimum_5S_if_3S_at_least_8_percent': min(b['minimum_5S_if_3S_at_least_8_percent'] for b in bounds)}


def proposal():
    if C.COIN_CHANCE != .0375:
        raise ValueError('This tuning certificate is specifically for the agreed 3.75% coin rate.')
    low = calculate(jump_elevators(0))
    max_skip = 80 - C.ELEVATORS[1][6]
    high = calculate(jump_elevators(max_skip))
    skip_for_cap = max_skip * (.25 - low[5]['visits'][6]) / (high[5]['visits'][6] - low[5]['visits'][6])
    skip_for_three = max_skip * (.08 - low[3]['visits'][6]) / (high[3]['visits'][6] - low[3]['visits'][6])
    hard_cap = jump_elevators(floor(skip_for_cap * 10000) / 10000)
    preserve_three = jump_elevators(ceil(skip_for_three * 10000) / 10000)
    return {'applied_to_game': False, 'status': 'joint_targets_infeasible',
            'uniform_coin_chance': C.COIN_CHANCE,
            'targets': {'3S_6F': [.08, .10], '5S_6F': [.15, .25]},
            'assumptions': 'current initial floors, persistent buffs, spin counts and Scatter retriggers; 1F–3F failure independently adjustable between 20% and 25%; unbuffed 1F–4F direct-to-6F weights fixed; additional 1F→5F skip retained',
            'fixed_direct_six_weights': {f: C.ELEVATORS[f][6] for f in range(1, 5)},
            'certificate_scope': 'relaxed superset allowing any direct-to-6F weights; its infeasibility bound also applies to these fixed weights; candidates are not certified as exact optima under the new restriction',
            'sixth_floor_lower_bounds': {s: safe_elevator_lower_bound(s) for s in (3, 4, 5)},
            'certificate': tradeoff_certificate(), 'baseline': calculate(),
            'candidate_elevators': hard_cap, 'candidate': calculate(hard_cap),
            'preserve_3S_elevators': preserve_three, 'preserve_3S': calculate(preserve_three)}


if __name__ == '__main__':
    print(json.dumps(proposal(), ensure_ascii=False, indent=2))
