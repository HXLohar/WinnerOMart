from math import comb
import unittest
from unittest.mock import patch

import config as C
from tools.bonus_odds import calculate, floor_completion, middle_visit_probability, visit_probabilities
from tools.propose_bonus_tuning import proposal, safe_elevator_lower_bound, upper_hull


class BonusOddsTests(unittest.TestCase):
    def test_uniform_rate_feasibility_check_does_not_change_live_rules(self):
        before = calculate()
        elevators = {floor: dict(options) for floor, options in C.ELEVATORS.items()}
        result = proposal()
        self.assertFalse(result['applied_to_game'])
        self.assertEqual(C.ELEVATORS, elevators)
        self.assertEqual(calculate(), before)
        self.assertEqual(result['status'], 'joint_targets_infeasible')
        self.assertEqual(result['uniform_coin_chance'], .0375)
        self.assertAlmostEqual(result['sixth_floor_lower_bounds'][5], safe_elevator_lower_bound(5, .0375))

    def test_current_three_point_seven_five_percent_sixth_floor_odds(self):
        result = calculate()
        for scatters, expected in ((3, .049378496012), (4, .115169918345), (5, .234951578254)):
            self.assertAlmostEqual(result[scatters]['visits'][6], expected, places=11)

    def test_fixed_direct_six_candidates_straddle_targets(self):
        result = proposal()
        candidate = result['candidate']
        self.assertGreaterEqual(candidate[5]['visits'][6], .15)
        self.assertLessEqual(candidate[5]['visits'][6], .25)
        bound = result['certificate']['maximum_3S_if_5S_at_most_25_percent']
        self.assertLess(bound, .08)
        self.assertGreaterEqual(bound, candidate[3]['visits'][6] - 1e-12)
        self.assertLess(candidate[3]['visits'][6], .08)
        self.assertAlmostEqual(candidate[3]['visits'][6], .075073166761, places=11)
        self.assertEqual(result['certificate']['vertices'], 7680)
        for floor in (1, 2, 3):
            self.assertEqual(result['candidate_elevators'][floor][0], 20)
        self.assertGreater(result['candidate_elevators'][1][6], 0)
        for floor, chance in {1: .01, 2: .05, 3: .25, 4: 1.5}.items():
            self.assertEqual(C.ELEVATORS[floor][6], chance)
            self.assertEqual(result['candidate_elevators'][floor][6], chance)
            self.assertEqual(result['preserve_3S_elevators'][floor][6], chance)
        alternative = result['preserve_3S']
        self.assertGreaterEqual(alternative[3]['visits'][6], .08)
        self.assertLessEqual(alternative[3]['visits'][6], .10)
        self.assertGreater(alternative[5]['visits'][6], .25)
        alternative_bound = result['certificate']['minimum_5S_if_3S_at_least_8_percent']
        self.assertGreaterEqual(alternative[5]['visits'][6], alternative_bound)
        self.assertAlmostEqual(alternative[5]['visits'][6], .256217844421, places=11)
        for row in result['candidate_elevators'].values():
            self.assertAlmostEqual(sum(row.values()), 100)

    def test_upper_hull_keeps_only_highest_frontier(self):
        self.assertEqual(upper_hull([(0, 0), (1, .5), (1, 1), (2, 0)]),
                         [(0, 0), (1, 1), (2, 0)])

    def test_middle_floor_union_counts_first_entry_only(self):
        with patch.object(C, 'COIN_CHANCE', 1), \
             patch.object(C, 'INITIAL_FLOOR_WEIGHTS', (100, 0, 0, 0, 0, 0)):
            sequential = {floor: {floor + 1: 100} for floor in range(1, 6)}
            self.assertEqual(middle_visit_probability([], sequential), 1)
            self.assertEqual(middle_visit_probability([], {floor: {6: 100} for floor in range(1, 6)}), 0)
        with patch.object(C, 'COIN_CHANCE', 0):
            self.assertAlmostEqual(middle_visit_probability([]), .0399)

    def test_safe_elevator_lower_bound_counts_direct_start_and_all_checks(self):
        direct_six = C.INITIAL_FLOOR_WEIGHTS[5] / sum(C.INITIAL_FLOOR_WEIGHTS)
        self.assertAlmostEqual(safe_elevator_lower_bound(5, 0), direct_six, places=15)
        self.assertAlmostEqual(safe_elevator_lower_bound(5, 1), direct_six + (1 - direct_six) * .75)
        self.assertLessEqual(safe_elevator_lower_bound(5), calculate()[5]['visits'][6])

    def test_no_retriggers_matches_binomial_coin_count(self):
        with patch.object(C, 'BONUS_SCATTER_CHANCE', 0):
            for buffs, cells, target in (([], 120, 5), (['extra_spin'], 144, 5), (['head_start'], 120, 4)):
                expected = 1 - sum(comb(cells, k) * C.COIN_CHANCE**k * (1 - C.COIN_CHANCE)**(cells - k)
                                   for k in range(target))
                self.assertAlmostEqual(floor_completion(2, buffs), expected, places=13)

    def test_no_coins_means_only_initial_floor_is_visited(self):
        with patch.object(C, 'COIN_CHANCE', 0):
            visits = visit_probabilities(C.BUFFS)
        total = sum(C.INITIAL_FLOOR_WEIGHTS)
        for floor, weight in enumerate(C.INITIAL_FLOOR_WEIGHTS, 1):
            self.assertAlmostEqual(visits[floor], weight / total)

    def test_skipping_a_floor_does_not_count_as_visiting_it(self):
        with patch.object(C, 'COIN_CHANCE', 1), \
             patch.object(C, 'INITIAL_FLOOR_WEIGHTS', (0, 0, 0, 100, 0, 0)), \
             patch.object(C, 'ELEVATORS', {floor: {6: 100} for floor in range(1, 6)}):
            visits = visit_probabilities([])
        self.assertEqual(visits[4], 1)
        self.assertEqual(visits[5], 0)
        self.assertEqual(visits[6], 1)

    def test_safe_elevator_normalizes_and_direct_six_counts(self):
        with patch.object(C, 'COIN_CHANCE', 1), \
             patch.object(C, 'INITIAL_FLOOR_WEIGHTS', (0, 0, 0, 0, 100, 0)):
            self.assertAlmostEqual(visit_probabilities([])[6], .7)
            self.assertAlmostEqual(visit_probabilities(['safe_elevator'])[6], 1)
        with patch.object(C, 'INITIAL_FLOOR_WEIGHTS', (0, 0, 0, 0, 0, 100)):
            visits = visit_probabilities([])
            self.assertEqual([visits[floor] for floor in (4, 5, 6)], [0, 0, 1])

    def test_collect_before_expansion_makes_all_coin_floors_equivalent(self):
        base = floor_completion(2, [])
        for floor in range(1, 6):
            self.assertAlmostEqual(floor_completion(floor, []), base)
        for buff in ('extra_spin', 'head_start', 'extra_scatter'):
            self.assertGreater(floor_completion(2, [buff]), base)
        with patch.object(C, 'SYMBOL_WEIGHTS', {**C.SYMBOL_WEIGHTS, 'W': 0}):
            self.assertAlmostEqual(floor_completion(1, []), base)

    def test_buff_sets_and_probability_ranges(self):
        results = calculate()
        self.assertEqual([len(results[s]['buff_subsets']) for s in (3, 4, 5)], [4, 6, 4])
        for scatter in (3, 4, 5):
            self.assertTrue(all(0 <= probability <= 1 for probability in results[scatter]['visits'].values()))
        for floor in (4, 5, 6):
            self.assertLess(results[3]['visits'][floor], results[4]['visits'][floor])
            self.assertLess(results[4]['visits'][floor], results[5]['visits'][floor])


if __name__ == '__main__':
    unittest.main()
