"""Check the uniform-coin-rate constraint before proposing elevator-only tuning.

Run: python -m tools.propose_bonus_tuning
The earlier floor-specific coin-rate proposal is withdrawn; no live rules change.
"""
from itertools import combinations
import json

import config as C
from tools.bonus_odds import calculate, floor_completion


def safe_elevator_lower_bound(scatters, coin_chance=None):
    """6F lower bound even if every unsafe-elevator run fails immediately.

    Safe-elevator runs cannot fail an elevator. Making them visit every floor
    maximizes the required coin checks, hence minimizes their chance of 6F.
    Any upward skip removes checks and cannot lower their 6F probability.
    """
    if type(scatters) is not int or scatters not in (3, 4, 5):
        raise ValueError('Scatter count must be 3, 4 or 5.')
    initial = [weight / sum(C.INITIAL_FLOOR_WEIGHTS) for weight in C.INITIAL_FLOOR_WEIGHTS]
    subsets = list(combinations(C.BUFFS, scatters - 2))
    lower_bound = initial[5]
    for buffs in subsets:
        if 'safe_elevator' in buffs:
            completion = floor_completion(1, buffs, coin_chance)
            lower_bound += sum(initial[floor - 1] * completion**(6 - floor)
                               for floor in range(1, 6)) / len(subsets)
    return lower_bound


def proposal():
    bounds = {scatters: safe_elevator_lower_bound(scatters) for scatters in (3, 4, 5)}
    coin_chance = .03955
    elevators = {
        1: {0: 25, 3: 75},
        2: {0: 25, 3: 65, 4: 10},
        3: {0: 25, 4: 75},
        4: {0: 5, 5: 95},
        5: {0: 0, 6: 100},
    }
    return {
        'applied_to_game': False,
        'status': 'sixth_floor_targets_met_with_middle_floor_tradeoff',
        'uniform_coin_chance': C.COIN_CHANCE,
        'candidate_uniform_coin_chance': coin_chance,
        'candidate_elevators': elevators,
        'candidate': calculate(elevators, {floor: coin_chance for floor in range(1, 6)}),
        'priority': '6F targets first; middle-floor decreases accepted',
        'targets': {'3S_6F': [.12, .15], '5S_6F_max': .35},
        'sixth_floor_lower_bounds': bounds,
        'assumptions': 'current initial floors, persistent buffs, spin counts and Scatter retriggers; all elevators strictly upward',
        'baseline': calculate(),
        'uniform_rate_sensitivity_lower_bounds': {
            str(rate): {scatters: safe_elevator_lower_bound(scatters, rate) for scatters in (3, 4, 5)}
            for rate in (.035, .04, .045, C.COIN_CHANCE)
        },
    }


if __name__ == '__main__':
    print(json.dumps(proposal(), ensure_ascii=False, indent=2))
