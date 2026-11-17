"""Numerical bonus visit probabilities from the current engine rules.

Run from the repository root: python -m tools.bonus_odds
Only actually visited floors count. This does not calculate RTP or payout EV.
"""
from itertools import combinations
from math import comb
import json

import config as C


def multiply(a, b, terms):
    result = [0.0] * terms
    for i, left in enumerate(a[:terms]):
        for j, right in enumerate(b[:terms - i]):
            result[i + j] += left * right
    return result


def power(poly, exponent, terms):
    result = [1.0] + [0.0] * (terms - 1)
    for _ in range(exponent):
        result = multiply(result, poly, terms)
    return result


def binomial(trials, chance, terms):
    return [comb(trials, k) * chance**k * (1 - chance)**(trials - k)
            if k <= trials else 0.0 for k in range(terms)]


def floor_completion(floor, buffs, coin_chance=None):
    """P(collect five coins before exhausting this floor's spins).

    Each spin either produces no additional spins or spawns 2/3 more.
    F(z) = A(z) + B(z) F(z)^extra is the coin-count PGF for one
    starting spin and all its descendants. Only coefficients below the
    remaining coin target are needed to compute the failure probability.
    """
    if floor not in range(1, 6):
        raise ValueError('Coin collection is defined only on floors 1–5.')
    terms = 4 if 'head_start' in buffs else 5
    spins = 6 if 'extra_spin' in buffs else 5
    extra = 3 if 'extra_scatter' in buffs else 2
    scatter = C.BONUS_SCATTER_CHANCE
    coin_chance = C.COIN_CHANCE if coin_chance is None else coin_chance
    if not 0 <= coin_chance <= 1:
        raise ValueError('Coin probability must be between zero and one.')
    if not 0 <= scatter < 1 / extra:
        raise ValueError('This calculation requires a subcritical retrigger rate.')

    # Coins are collected and removed before Wild expansion: all 24 original
    # cells are eligible on every coin floor, independently of Scatter.
    no_scatter = with_scatter = binomial(24, coin_chance, terms)
    a = [(1 - scatter) * value for value in no_scatter]
    b = [scatter * value for value in with_scatter]
    branch = [0.0] * terms
    for _ in range(1000):
        descendants = multiply(b, power(branch, extra, terms), terms)
        updated = [x + y for x, y in zip(a, descendants)]
        if sum(abs(x - y) for x, y in zip(updated, branch)) < 1e-15:
            return max(0.0, min(1.0, 1 - sum(power(updated, spins, terms))))
        branch = updated
    raise ArithmeticError('Coin-count generating function did not converge.')


def visit_probabilities(buffs, elevators=None, coin_chances=None):
    """Increasing-floor DAG: add probability only to the selected destination."""
    total = sum(C.INITIAL_FLOOR_WEIGHTS)
    visits = {floor: weight / total for floor, weight in enumerate(C.INITIAL_FLOOR_WEIGHTS, 1)}
    elevators = C.ELEVATORS if elevators is None else elevators
    coin_chances = {} if coin_chances is None else coin_chances
    for floor in range(1, 6):
        completion = floor_completion(floor, buffs, coin_chances.get(floor))
        options = {dest: weight for dest, weight in elevators[floor].items()
                   if dest or 'safe_elevator' not in buffs}
        denominator = sum(options.values())
        for destination, weight in options.items():
            if destination:
                if destination <= floor:
                    raise ValueError('The calculation requires elevators to move strictly upward.')
                visits[destination] += visits[floor] * completion * weight / denominator
    return visits


def middle_visit_probability(buffs, elevators=None, coin_chances=None):
    """First entry into 3F–5F, counted once even if several middle floors are visited."""
    elevators = C.ELEVATORS if elevators is None else elevators
    coin_chances = {} if coin_chances is None else coin_chances
    total = sum(C.INITIAL_FLOOR_WEIGHTS)
    incoming = {floor: weight / total for floor, weight in enumerate(C.INITIAL_FLOOR_WEIGHTS, 1)}
    reached = sum(incoming[floor] for floor in (3, 4, 5))
    for floor in (1, 2):
        completion = floor_completion(floor, buffs, coin_chances.get(floor))
        options = {dest: weight for dest, weight in elevators[floor].items()
                   if dest or 'safe_elevator' not in buffs}
        denominator = sum(options.values())
        for destination, weight in options.items():
            probability = incoming[floor] * completion * weight / denominator
            if destination in (3, 4, 5):
                reached += probability
            elif destination == 2:
                incoming[2] += probability
    return reached


def calculate(elevators=None, coin_chances=None):
    results = {}
    for scatters in (3, 4, 5):
        subsets = list(combinations(C.BUFFS, scatters - 2))
        breakdown = [{'buffs': list(buffs), 'visits': visit_probabilities(buffs, elevators, coin_chances),
                      'middle_visit_probability': middle_visit_probability(buffs, elevators, coin_chances)} for buffs in subsets]
        results[scatters] = {
            'visits': {floor: sum(item['visits'][floor] for item in breakdown) / len(subsets)
                       for floor in range(1, 7)},
            'buff_subsets': breakdown,
            'middle_visit_probability': sum(item['middle_visit_probability'] for item in breakdown) / len(subsets),
        }
    return results


if __name__ == '__main__':
    print(json.dumps(calculate(), ensure_ascii=False, indent=2))
