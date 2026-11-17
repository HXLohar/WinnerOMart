from decimal import Decimal
from collections import Counter
import json
import random
import unittest
from unittest.mock import patch

import config as C
from engine import Game, Wheel, REEL_STRIPS, grow_multipliers, line_wins
from app import Bridge


def board(symbol='H1'):
    return [[symbol] * 4 for _ in range(6)]


def single_line(symbols, line=0):
    grid = board('WHEEL_UPGRADE')
    for col, row in enumerate(C.PAYLINES[line]):
        grid[col][row] = symbols[col]
    return grid


class PayTests(unittest.TestCase):
    def test_reference_lines(self):
        expected = ('222222', '333333', '111111', '444444', '123321', '234432',
                    '321123', '432234', '233332', '344443', '122221', '211112',
                    '322223', '433334', '112211', '223322', '334433', '221122', '332233', '443344')
        self.assertEqual(tuple(''.join(str(r + 1) for r in line) for line in C.PAYLINES), expected)
        self.assertEqual(len(set(C.PAYLINES)), 20)

    def test_all_symbols_lengths_and_lines(self):
        for symbol in C.NORMAL:
            for count in range(3, 7):
                for line in range(20):
                    with self.subTest(symbol=symbol, count=count, line=line):
                        sequence = [symbol] * count + ['S'] * (6 - count)
                        wins = line_wins(single_line(sequence, line), Decimal(2))
                        win = next(w for w in wins if w['line'] == line + 1)
                        self.assertEqual(win['count'], count)
                        self.assertEqual(Decimal(win['amount']), C.PAYTABLE[symbol][count - 3] * 2)

    def test_leading_wild_and_special_block(self):
        wins = line_wins(single_line(['W', 'W', 'M1', 'M1', 'S', 'M1']), Decimal(1))
        self.assertEqual(wins[0]['symbol'], 'M1')
        self.assertEqual(wins[0]['count'], 4)
        for special in ('S', 'MYSTERY', 'WHEEL_UPGRADE'):
            self.assertFalse(line_wins(single_line(['W', 'W', special, 'H1', 'H1', 'H1']), Decimal(1)))

    def test_full_wild_and_total_bet(self):
        wins = line_wins(board('W'), Decimal(2))
        self.assertEqual(len(wins), 20)
        self.assertEqual(sum(Decimal(w['amount']) for w in wins), Decimal(4000))
        wins = line_wins(board('W'), Decimal(1), {'H1': 10, 'M1': 30})
        self.assertEqual(wins[0]['amount'], '3000')

    def test_exact_decimal(self):
        wins = line_wins(single_line(['M2'] * 4 + ['S'] * 2), Decimal(3))
        self.assertEqual(Decimal(wins[0]['amount']), Decimal('4.8'))

    def test_multiplier_examples_and_longest_once(self):
        values = dict.fromkeys(C.NORMAL, 0)
        wins = line_wins(board('L2'), Decimal(1), values)
        for win in wins:
            win['count'] = 4
        grow_multipliers(values, wins)
        self.assertEqual(values['L2'], 10)
        result = line_wins(single_line(['L2', 'L2', 'L2', 'L2', 'W', 'L2']), Decimal(1), values)
        self.assertEqual(Decimal(result[0]['amount']), Decimal(20))
        grow_multipliers(values, result)
        self.assertEqual(values['L2'], 35)

    def test_wild_growth_overrides_other_wins_once(self):
        values = dict.fromkeys(C.NORMAL, 0)
        grow_multipliers(values, [{'symbol': 'W', 'count': 6}] * 2 + [{'symbol': 'H1', 'count': 6}])
        self.assertEqual(set(values.values()), {25})


class FeatureTests(unittest.TestCase):
    def test_reel_strips_have_weighted_normal_stacks(self):
        for strip in REEL_STRIPS:
            self.assertEqual(Counter(strip), Counter({s: C.SYMBOL_WEIGHTS[s] * 9 for s in C.NORMAL}))
            self.assertTrue(any(len(set(strip[i:i + 5])) == 1 for i in range(len(strip) - 4)))
        game = Game(42)
        with patch.object(C, 'SYMBOL_WEIGHTS', {**C.SYMBOL_WEIGHTS, 'W': 0}):
            grids = [game._generate(4, None) for _ in range(40)]
        full_stacks = sum(len(set(col)) == 1 for grid in grids for col in grid)
        self.assertGreater(full_stacks, 40)
        self.assertNotIn('W', [s for grid in grids for col in grid for s in col])

    def test_floor_spin_progress_retrigger_and_reset(self):
        game = Game(42)
        game.configure_test(42, 1, [], None)
        self.assertEqual((game.state()['floor_spins_played'], game.state()['floor_spins_total']), (0, 5))
        grid = board('L1'); grid[5][0] = 'S'
        game.queue_board(grid)
        state = game.spin()
        self.assertEqual((state['floor_spins_played'], state['floor_spins_total'], state['spins_left']), (1, 7, 6))
        self.assertEqual((state['last_result']['spin_number'], state['last_result']['spin_total']), (1, 7))
        game.enter_floor(2)
        self.assertEqual((game.floor_spins_played, game.floor_spins_total), (0, 5))
        game.spins_left = 1
        game.coins = 0
        with patch.object(C, 'COIN_CHANCE', 0), patch.object(C, 'BONUS_SCATTER_CHANCE', 0):
            state = game.spin()
        self.assertEqual((state['floor'], state['floor_spins_played'], state['floor_spins_total']), (0, 0, 0))

    def run_feature(self, feature, seed=42, grid=None):
        game = Game()
        game.configure_test(seed, 0, [], feature)
        if grid is not None:
            game.queue_board(grid)
        result = game.spin()['last_result']
        self.assertEqual(result['feature'], feature)
        self.assertNotIn('S', [s for col in result['original'] for s in col])
        self.assertEqual(result['coin_cells'], [])
        self.assertEqual(game.floor, 0)
        self.assertEqual(game.balance, Decimal(9999) + Decimal(result['total']))
        self.assertEqual(set(game.multipliers.values()), {0})
        self.assertIsNone(game.wheel)
        self.assertIsNone(game.next_feature)
        return result

    def test_all_features_no_scatter_no_coins(self):
        for feature in range(1, 6):
            for seed in range(30):
                self.run_feature(feature, seed)

    def test_main_wild_guaranteed_and_expands(self):
        for seed in range(80):
            result = self.run_feature(1, seed)
            self.assertTrue(any('W' in col for col in result['original']))
            for col in result['grid']:
                if 'W' in col:
                    self.assertEqual(col, ['W'] * 4)

    def test_main_mystery_range_and_common_reveal(self):
        counts = set()
        for seed in range(100):
            result = self.run_feature(2, seed)
            count = sum(col.count('MYSTERY') for col in result['original'])
            counts.add(count)
            self.assertTrue(6 <= count <= 12)
            cells = [result['revealed'][col][row] for col in range(6) for row in range(4)
                     if result['original'][col][row] == 'MYSTERY']
            self.assertLessEqual(len(set(cells) - {'W'}), 1)
        self.assertEqual(counts, set(range(6, 13)))

    def test_main_multipliers_apply_before_pay_and_expire(self):
        result = self.run_feature(3, grid=board('H1'))
        selected = [v for v in result['multipliers'].values() if v]
        self.assertTrue(3 <= len(selected) <= 6)
        self.assertTrue(set(selected) <= set(C.MAIN_MULTIPLIERS))
        expected = Decimal(2000) * max(1, result['multipliers']['H1'])
        self.assertEqual(Decimal(result['total']), expected)

    def test_main_products_only(self):
        for seed in range(30):
            result = self.run_feature(4, seed)
            self.assertFalse(set(s for col in result['grid'] for s in col) & set(C.LOW))

    def test_main_wheel_instant_payout_with_or_without_upgrades(self):
        for count in range(5):
            grid = board('M1')
            for col in range(1, count + 1):
                grid[col][0] = 'WHEEL_UPGRADE'
            result = self.run_feature(5, grid=grid)
            self.assertEqual(sum(e['type'] == 'wheel_upgrade' for e in result['events']), count)
            self.assertEqual(result['events'][-1]['type'], 'wheel')
            self.assertEqual(Decimal(result['total']), Decimal(result['line_total']) + Decimal(result['events'][-1]['amount']))
            if count == 0:
                self.assertEqual(result['wheel'], Wheel(main_game=True).snapshot())

    def test_main_upgrade_count_distribution(self):
        game = Game(5)
        counts = [0] * 5
        for _ in range(5000):
            grid = game._generate(5, Wheel())
            count = sum(col.count('WHEEL_UPGRADE') for col in grid)
            self.assertLessEqual(count, 4)
            counts[count] += 1
        self.assertTrue(1800 < counts[1] < 2200)
        self.assertTrue(0 < sum(counts[2:]) < 100)

    def test_random_feature_branch(self):
        game = Game(3)
        with patch.object(C, 'MAIN_FEATURE_CHANCE', 1):
            result = game.spin()['last_result']
            self.assertIn(result['feature'], range(1, 6))
        with patch.object(C, 'MAIN_FEATURE_CHANCE', 0):
            result = game.spin()['last_result']
            self.assertEqual(result['feature'], 0)


class BonusTests(unittest.TestCase):
    def test_trigger_buffs_and_starting_floor(self):
        for scatter_count in (3, 4, 5):
            game = Game(20)
            game.next_feature = 0
            grid = board('M1')
            for col in range(1, scatter_count + 1):
                grid[col][0] = 'S'
            game.next_board = grid
            state = game.spin()
            self.assertTrue(1 <= state['floor'] <= 6)
            self.assertEqual(len(state['buffs']), scatter_count - 2)
            self.assertEqual(len(set(state['buffs'])), scatter_count - 2)
            self.assertEqual(state['spins_left'], 6 if 'extra_spin' in state['buffs'] else 5)

    def test_floor_two_and_six_mystery_four_to_twelve(self):
        for floor in (2, 6):
            counts = set()
            for seed in range(100):
                game = Game()
                game.configure_test(seed, floor, [], None)
                result = game.spin()['last_result']
                count = sum(col.count('MYSTERY') for col in result['original'])
                self.assertTrue(4 <= count <= 12)
                counts.add(count)
                if floor == 6:
                    self.assertEqual(result['coin_cells'], [])
                    self.assertFalse(set(s for col in result['grid'] for s in col) & set(C.LOW))
            self.assertEqual(counts, set(range(4, 13)))

    def test_expanding_wild_never_coexists_with_standalone_specials(self):
        for floor in (1, 6):
            for seed in range(100):
                game = Game()
                game.configure_test(seed, floor, [], None)
                result = game.spin()['last_result']
                for col, cells in enumerate(result['grid']):
                    if 'W' in cells:
                        self.assertEqual(cells, ['W'] * 4)
                        self.assertNotIn('S', result['original'][col])
                        self.assertNotIn('WHEEL_UPGRADE', result['original'][col])

    def test_wheel_upgrade_on_expanding_wild_reel_is_rejected(self):
        game = Game(1)
        game.enter_floor(6)
        grid = board('M1')
        grid[1][0] = 'W'
        grid[1][1] = 'WHEEL_UPGRADE'
        for col in range(2, 6):
            grid[col][0] = 'MYSTERY'
        with self.assertRaisesRegex(ValueError, '同軸'):
            game.validate_board(grid)

    def test_floor_one_collects_and_removes_coins_before_wild_expansion(self):
        game = Game(1)
        game.enter_floor(1)
        game.next_board = board('M1')
        game.next_board[0][0] = 'W'
        with patch.object(C, 'COIN_CHANCE', 1):
            result = game.spin()['last_result']
        self.assertEqual(game.coins, 5)
        self.assertEqual(len(result['coin_cells']), 5)
        self.assertIn([0, 0], result['coin_cells'])
        self.assertEqual(result['original'][0], ['W', 'M1', 'M1', 'M1'])
        self.assertEqual(result['grid'][0], ['W'] * 4)
        events = [event['type'] for event in result['events']]
        self.assertEqual(events[0], 'reels_stop')
        self.assertLess(events.index('coins'), events.index('wild_expand'))
        self.assertLess(events.index('wild_expand'), events.index('lines'))
        collection = next(event for event in result['events'] if event['type'] == 'coins')
        self.assertEqual(collection['before'], 0)
        self.assertEqual(collection['total'], 5)
        self.assertEqual(collection['cells'], result['coin_cells'])
        expansion = next(event for event in result['events'] if event['type'] == 'wild_expand')
        self.assertEqual(expansion['grid'], result['grid'])
        game.next_board = board('W')
        with patch.object(C, 'COIN_CHANCE', 1):
            self.assertEqual(game.spin()['last_result']['coin_cells'], [])
        self.assertEqual(game.coins, 5)

    def test_scatter_adds_two_or_three_without_charge(self):
        for buffs, extra in (([], 2), (['extra_scatter'], 3)):
            game = Game()
            game.configure_test(5, 3, buffs, None)
            grid = board('M1'); grid[5][0] = 'S'
            game.next_board = grid
            before = game.balance
            state = game.spin()
            self.assertEqual(state['spins_left'], 5 - 1 + extra)
            self.assertEqual(game.balance, before + Decimal(state['last_result']['total']))

    def test_coin_cap_and_stop(self):
        game = Game()
        game.configure_test(1, 3, [], None)
        game.next_board = board('M1')
        game.coins = 4
        with patch.object(C, 'COIN_CHANCE', 1):
            result = game.spin()['last_result']
            self.assertEqual(len(result['coin_cells']), 1)
            self.assertEqual(game.coins, 5)
            game.next_board = board('M1')
            self.assertEqual(game.spin()['last_result']['coin_cells'], [])

    def test_floor_multiplier_uses_before_then_updates(self):
        game = Game()
        game.configure_test(1, 3, [], None)
        game.next_board = board('L2')
        state = game.spin()
        self.assertEqual(Decimal(state['last_result']['line_total']), Decimal(40))
        self.assertEqual(state['multipliers']['L2'], 25)
        game.next_board = board('L2')
        self.assertEqual(Decimal(game.spin()['last_result']['line_total']), Decimal(1000))

    def test_new_floor_resets_state_and_keeps_buffs(self):
        game = Game(1)
        game.buffs = list(C.BUFFS)
        game.enter_floor(5)
        game.multipliers['H1'] = 100
        game.wheel.center = C.WHEEL_CENTER * 4
        game.coins = 5
        game.enter_floor(6)
        self.assertEqual(game.spins_left, 6)
        self.assertEqual(game.coins, 0)
        self.assertEqual(set(game.multipliers.values()), {0})
        self.assertEqual(game.wheel.center, C.WHEEL_CENTER)
        self.assertEqual(game.buffs, list(C.BUFFS))

    def test_safe_elevator_excludes_failure(self):
        game = Game(1)
        game.buffs = ['safe_elevator']
        for floor in range(1, 6):
            game.enter_floor(floor)
            game.coins = 5
            events = []
            with patch.object(game.rng, 'choices', wraps=game.rng.choices) as choose:
                game._finish_floor(events)
            self.assertGreater(game.floor, floor)
            args = choose.call_args.args
            self.assertNotIn(0, args[0])
            self.assertEqual(args[1], [v for k, v in C.ELEVATORS[floor].items() if k])

    def test_wheel_before_elevator_and_bonus_end(self):
        game = Game(1)
        game.enter_floor(5)
        game.coins = 5
        game.buffs = ['safe_elevator']
        events = []
        game._finish_floor(events)
        self.assertEqual([e['type'] for e in events], ['wheel', 'elevator'])
        self.assertEqual(game.floor, 6)
        self.assertEqual(game.wheel.snapshot(), Wheel().snapshot())
        events = []
        game._finish_floor(events)
        self.assertEqual([e['type'] for e in events], ['wheel', 'bonus_end'])
        self.assertEqual(game.floor, 0)
        self.assertIsNone(game.wheel)

    def test_failure_and_not_enough_coins_end_bonus(self):
        for coins in (0, 5):
            game = Game(1)
            game.enter_floor(1)
            game.coins = coins
            events = []
            with patch.object(game.rng, 'choices', return_value=[0]):
                game._finish_floor(events)
            self.assertEqual(game.floor, 0)
            self.assertEqual(events[-1]['type'], 'bonus_end')
            self.assertEqual(any(e['type'] == 'elevator' for e in events), coins == 5)

    def test_final_spin_scatter_retrigger_prevents_end(self):
        game = Game(5)
        game.enter_floor(5)
        game.spins_left = 1
        game.next_board = board('M1')
        game.next_board[5][0] = 'S'
        result = game.spin()
        self.assertEqual(result['spins_left'], 2)
        self.assertFalse(any(e['type'] == 'wheel' for e in result['last_result']['events']))


class BuyBonusTests(unittest.TestCase):
    def test_three_tiers_total_cost_buffs_and_same_bonus_entry(self):
        for scatters, multiplier in ((3, 100), (4, 250), (5, 650)):
            with self.subTest(scatters=scatters):
                game, natural = Game(42), Game(42)
                game.set_bet(5)
                natural.start_bonus(scatters)
                result = game.buy_bonus(scatters)
                self.assertEqual(game.balance, Decimal(10000 - 5 * multiplier))
                self.assertEqual(game.bet, 5)
                self.assertEqual(len(game.buffs), scatters - 2)
                self.assertEqual(game.buffs, natural.buffs)
                self.assertEqual(game.floor, natural.floor)
                self.assertEqual(game.spins_left, natural.spins_left)
                self.assertEqual(game.coins, natural.coins)
                self.assertEqual(game.rng.getstate(), natural.rng.getstate())
                round_result = result['last_result']
                self.assertEqual(round_result['purchase'], scatters)
                self.assertEqual(sum(col.count('S') for col in round_result['grid']), scatters)
                self.assertEqual(round_result['wins'], [])
                self.assertEqual(round_result['total'], '0')
                self.assertEqual(round_result['events'][0]['cost'], str(5 * multiplier))
                self.assertEqual(round_result['events'][-1]['type'], 'bonus_start')

    def test_exact_balance_and_free_spin_no_additional_charge(self):
        game = Game(8)
        game.balance = Decimal(650)
        game.buy_bonus(5)
        self.assertEqual(game.balance, 0)
        result = game.spin()
        self.assertEqual(game.balance, Decimal(result['last_result']['total']))

    def test_insufficient_balance_preserves_state_and_random_sequence(self):
        for scatters, cost in ((3, 100), (4, 250), (5, 650)):
            game = Game(4)
            game.balance = Decimal(cost) - 1
            before, rng = game.state(), game.rng.getstate()
            with self.assertRaisesRegex(ValueError, '餘額不足'):
                game.buy_bonus(scatters)
            self.assertEqual(game.state(), before)
            self.assertEqual(game.rng.getstate(), rng)

    def test_invalid_tier_and_active_bonus_rejected(self):
        game = Game(1)
        for invalid in (None, True, '3', 3.0, 0, 2, 6, [], {}):
            before = game.state()
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                game.buy_bonus(invalid)
            self.assertEqual(before, game.state())
        game.buy_bonus(3)
        before = game.state()
        with self.assertRaisesRegex(ValueError, '期間不能購買'):
            game.buy_bonus(5)
        self.assertEqual(before, game.state())

    def test_purchase_clears_queued_test_spin(self):
        game = Game()
        game.configure_test(42, 0, [], 0)
        game.queue_board(board('H1'))
        game.buy_bonus(3)
        self.assertIsNone(game.next_feature)
        self.assertIsNone(game.next_board)
        self.assertTrue(game.testing)

    def test_bridge_prices_purchase_and_repeated_purchase(self):
        api = Bridge()
        self.assertEqual(api.rules()['bonus_buy_costs'], {3: 100, 4: 250, 5: 650})
        self.assertTrue(api.set_bet(20)['ok'])
        before = api.get_state()['state']
        self.assertFalse(api.buy_bonus(5)['ok'])
        self.assertEqual(api.get_state()['state'], before)
        self.assertTrue(api.buy_bonus(4)['ok'])
        purchased = api.get_state()['state']
        self.assertEqual(purchased['balance'], '5000')
        self.assertFalse(api.buy_bonus(3)['ok'])
        self.assertEqual(purchased, api.get_state()['state'])


class WheelTests(unittest.TestCase):
    def test_initial_rings_and_uniform_index_selection(self):
        wheel = Wheel()
        self.assertEqual([len(ring) for ring in wheel.rings], [16, 16, 16, 10])
        rng = random.Random(4)
        with patch.object(rng, 'randrange', side_effect=[0, 0, 0, 0]) as choose:
            result = wheel.spin(rng)
        self.assertEqual([call.args[0] for call in choose.call_args_list], [16, 16, 16, 10])
        self.assertEqual(result['multiplier'], C.WHEEL_CENTER)
        with patch.object(rng, 'randrange', return_value=5) as choose:
            self.assertEqual(wheel.spin(rng)['multiplier'], C.RING_MAX[0])
            self.assertEqual(choose.call_count, 1)

    def test_upgrade_counts_caps_and_saturation(self):
        wheel, rng = Wheel(), random.Random(30)
        changes = wheel.upgrade(rng)
        for ring, expected in enumerate(C.UPGRADE_COUNTS):
            ring_changes = [c for c in changes if c.get('ring') == ring + 1]
            self.assertEqual(len(ring_changes), expected)
            self.assertEqual(len({c['index'] for c in ring_changes}), expected)
        for _ in range(500):
            wheel.upgrade(rng)
            for ring, cap in zip(wheel.rings, C.ARROW_CAP):
                self.assertLessEqual(ring.count('A'), cap)
            self.assertLessEqual(wheel.center, wheel.center_limit)
        self.assertFalse(wheel.can_upgrade())
        before = wheel.snapshot()
        self.assertEqual(wheel.upgrade(rng), [])
        self.assertEqual(before, wheel.snapshot())

    def test_center_upgrade_capped(self):
        for main in (False, True):
            wheel, rng = Wheel(main_game=main), random.Random(2)
            wheel.center = wheel.center_limit - wheel.center_step
            with patch.object(rng, 'random', return_value=0):
                wheel.upgrade(rng)
                self.assertEqual(wheel.center, wheel.center_limit)
                wheel.upgrade(rng)
                self.assertEqual(wheel.center, wheel.center_limit)

    def test_main_and_bonus_prizes_stay_separate(self):
        bonus, main = Wheel(), Wheel(main_game=True)
        self.assertEqual(bonus.center, 1600)
        self.assertEqual(main.center, bonus.center)
        self.assertEqual(bonus.maximums, (14, 50, 200, 800))
        self.assertEqual(main.maximums, bonus.maximums)
        self.assertEqual(main.rings, bonus.rings)
        self.assertEqual(main.arrow_caps, (8, 5, 3, 1))
        for _ in range(100):
            main.upgrade(random.Random(_))
        for ring, cap, maximum in zip(main.rings, main.arrow_caps, main.maximums):
            self.assertLessEqual(ring.count('A'), cap)
            self.assertTrue(all(value == 'A' or value <= maximum for value in ring))
        self.assertEqual(bonus.snapshot(), Wheel().snapshot())


class BoundaryTests(unittest.TestCase):
    def test_nonwinning_spin_still_has_ordered_reel_and_payout_events(self):
        game = Game(1)
        game.next_feature = 0
        game.next_board = [[C.NORMAL[(2 * col + row) % len(C.NORMAL)] for row in range(4)] for col in range(6)]
        result = game.spin()['last_result']
        self.assertEqual([event['type'] for event in result['events']], ['reels_stop', 'lines'])
        self.assertEqual(result['events'][0]['grid'], result['original'])
        self.assertEqual(result['events'][1]['count'], 0)
        self.assertEqual(result['events'][1]['amount'], '0')

    def test_invalid_bets_and_bonus_lock(self):
        game = Game()
        for value in (0, -1, 'NaN', 'Infinity', '1.1', 'abc', None, True, 101):
            with self.subTest(value=value), self.assertRaises(ValueError):
                game.set_bet(value)
        game.set_bet(5)
        game.enter_floor(1)
        with self.assertRaises(ValueError):
            game.set_bet(10)
        self.assertEqual(game.bet, 5)

    def test_invalid_boards(self):
        game = Game()
        game.configure_test(1, 0, [], 0)
        for grid in ([], board('BAD'), board('S'), board('MYSTERY'), board('WHEEL_UPGRADE')):
            with self.assertRaises(ValueError):
                game.queue_board(grid)
        game.configure_test(1, 1, [], None)
        grid = board('M1'); grid[5][:2] = ['W', 'S']
        with self.assertRaises(ValueError):
            game.queue_board(grid)

    def test_bridge_rollback_and_no_public_game_object(self):
        api = Bridge()
        before = api.get_state()['state']
        self.assertFalse(api.set_bet('NaN')['ok'])
        self.assertEqual(before, api.get_state()['state'])
        self.assertFalse(hasattr(api, 'game'))
        api.configure_test(12, 0, [], 0)
        self.assertFalse(api.queue_board([['BAD'] * 6] * 4)['ok'])
        self.assertTrue(api.spin()['ok'])
        self.assertTrue(api.reset()['ok'])
        self.assertFalse(api.get_state()['state']['testing'])

    def test_insufficient_balance_does_not_mutate(self):
        game = Game(1)
        game.balance = Decimal(0)
        before = game.state()
        with self.assertRaises(ValueError):
            game.spin()
        self.assertEqual(game.state(), before)

    def test_fixed_seed_reproducible_json_and_complete_bonus(self):
        a, b = Game(9), Game(9)
        a.buffs = b.buffs = ['safe_elevator']
        a.enter_floor(1); b.enter_floor(1)
        turns = 0
        while a.floor and turns < 1000:
            self.assertEqual(a.spin(), b.spin())
            json.dumps(a.state())
            turns += 1
        self.assertEqual(a.floor, 0)
        self.assertLess(turns, 1000)

    def test_many_generated_rounds_are_valid(self):
        for floor in range(7):
            game = Game(100 + floor)
            game.testing = True
            if floor:
                game.enter_floor(floor)
            for _ in range(150):
                if floor and not game.floor:
                    game.enter_floor(floor)
                game.balance = max(game.balance, Decimal(1000))
                result = game.spin()
                self.assertGreaterEqual(game.balance, 0)
                self.assertTrue(0 <= game.coins <= 5)
                self.assertTrue(0 <= game.floor <= 6)
                self.assertEqual(len(result['last_result']['grid']), 6)


if __name__ == '__main__':
    unittest.main()
