from itertools import product
from decimal import Decimal
import unittest

import config as C
from engine import Wheel, line_wins
from tools.game_ev import (expected_maximum, line_ev, main_feature_evs,
                           ring_transition, wheel_state_ev, wheel_upgrade_evs)


class LineEVTests(unittest.TestCase):
    def test_deterministic_lines(self):
        self.assertEqual(line_ev([{'W': 1}] * 6), 100)
        self.assertEqual(line_ev([{'W': 1}] * 6, wild_multiplier=25), 2500)
        self.assertEqual(line_ev([{'H1': 1}] * 6), 100)
        self.assertEqual(line_ev([{'WHEEL_UPGRADE': 1}] * 6), 0)
        self.assertEqual(line_ev([{'W': 1}, {'W': 1}, {'L2': 1}, {'L2': 1}, {'S': 1}, {'L2': 1}]), .4)

    def test_formula_matches_enumerating_engine_for_every_sequence(self):
        probabilities = {'L1': .4, 'W': .2, 'WHEEL_UPGRADE': .4}
        brute = 0.0
        for sequence in product(probabilities, repeat=6):
            probability = 1.0
            for symbol in sequence:
                probability *= probabilities[symbol]
            grid = [[symbol] * 4 for symbol in sequence]
            wins = line_wins(grid, Decimal(1), {'L1': 10})
            value = sum(float(win['amount']) for win in wins) / len(C.PAYLINES)
            brute += probability * value
        self.assertAlmostEqual(line_ev([probabilities] * 6, {'L1': 10}, 10), brute, places=11)

    def test_expected_maximum(self):
        self.assertEqual(expected_maximum([5, 10], 1), 7.5)
        self.assertEqual(expected_maximum([5, 10], 2), 8.75)
        self.assertEqual(expected_maximum([25], 6), 25)


class WheelEVTests(unittest.TestCase):
    def test_initial_wheel_and_center_path(self):
        wheel = Wheel()
        self.assertAlmostEqual(wheel_state_ev(wheel), 22.419921875, places=12)
        self.assertEqual(wheel_upgrade_evs(0)[0]['gross_ev'], wheel_state_ev(wheel))
        wheel.rings = [['A'] * len(ring) for ring in wheel.rings]
        self.assertEqual(wheel_state_ev(wheel), C.WHEEL_CENTER)

    def test_transitions_conserve_mass_and_arrow_limits(self):
        for ring_index, ring in enumerate(C.INITIAL_RINGS):
            cap = C.ARROW_CAP[ring_index]
            initial = (ring.count('A'), ring.count(C.RING_MAX[ring_index]),
                       sum(value != 'A' and value < C.RING_MAX[ring_index] for value in ring))
            for state in (initial, (cap, len(ring) - cap - 1, 1)):
                transitions = ring_transition(ring_index, *state)
                self.assertAlmostEqual(sum(p for _, p in transitions), 1, places=13)
                for (a, m, u), p in transitions:
                    self.assertTrue(0 <= a <= cap)
                    self.assertEqual(a + m + u, len(ring))
                    self.assertGreater(p, 0)

    def test_all_upgrade_evs_monotonic_and_center_cap_included(self):
        values = wheel_upgrade_evs()
        self.assertEqual([v['upgrades'] for v in values], list(range(9)))
        self.assertTrue(all(a['gross_ev'] < b['gross_ev'] for a, b in zip(values, values[1:])))
        self.assertLess(values[8]['center_ev'], C.WHEEL_CENTER * (1 + 8 * .15))
        self.assertLess(values[8]['center_ev'], C.WHEEL_CENTER * 4)
        with self.assertRaises(ValueError):
            wheel_upgrade_evs(9)

    def test_feature_five_includes_weighted_wheel_ev(self):
        table = wheel_upgrade_evs(main_game=True)
        feature = main_feature_evs(table)[5]
        expected = sum(w * table[i]['gross_ev'] for i, w in enumerate(C.MAIN_UPGRADE_WEIGHTS)) / sum(C.MAIN_UPGRADE_WEIGHTS)
        self.assertAlmostEqual(feature['wheel_ev'], expected)
        self.assertAlmostEqual(feature['gross_ev'], feature['line_ev'] + expected)
        self.assertAlmostEqual(feature['net_ev'], feature['gross_ev'] - 1)

    def test_bonus_targets_and_lower_main_profile(self):
        bonus, main = wheel_upgrade_evs(), wheel_upgrade_evs(main_game=True)
        for count, low, high in ((0, 15, 25), (5, 300, 450), (8, 500, 700)):
            self.assertGreaterEqual(bonus[count]['gross_ev'], low)
            self.assertLessEqual(bonus[count]['gross_ev'], high)
        self.assertEqual(main[0]['gross_ev'], bonus[0]['gross_ev'])
        for b, m in zip(bonus[1:], main[1:]):
            self.assertLess(m['gross_ev'], b['gross_ev'])

    def test_main_transition_uses_its_own_cap(self):
        for index, ring in enumerate(C.INITIAL_RINGS):
            cap = C.MAIN_ARROW_CAP[index]
            state = (ring.count('A'), 1, len(ring) - ring.count('A') - 1)
            outcomes = ring_transition(index, *state, cap=cap)
            self.assertAlmostEqual(sum(p for _, p in outcomes), 1)
            self.assertTrue(all(a <= cap for (a, _, _), _ in outcomes))


if __name__ == '__main__':
    unittest.main()
