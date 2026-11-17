"""Run with: python app.py"""
import argparse
from copy import deepcopy
from pathlib import Path
from threading import Lock

import config as C
from engine import Game, amount


class Bridge:
    def __init__(self):
        self._game = Game()
        self._lock = Lock()

    def _call(self, action):
        with self._lock:
            previous = deepcopy(self._game)
            try:
                action()
                return {'ok': True, 'state': self._game.state()}
            except (ValueError, TypeError, KeyError) as error:
                self._game = previous
                return {'ok': False, 'error': str(error)}
            except Exception:
                self._game = previous
                import logging
                logging.exception('Game action failed; state restored')
                return {'ok': False, 'error': '操作未完成，遊戲狀態已還原。'}

    def get_state(self):
        return self._call(lambda: None)

    def spin(self):
        return self._call(lambda: self._game.spin())

    def buy_bonus(self, scatters):
        return self._call(lambda: self._game.buy_bonus(scatters))

    def set_bet(self, value):
        return self._call(lambda: self._game.set_bet(value))

    def reset(self):
        return self._call(lambda: setattr(self, '_game', Game()))

    def configure_test(self, seed, floor, buffs, feature):
        return self._call(lambda: self._game.configure_test(seed, floor, buffs, feature))

    def queue_board(self, rows):
        def queue():
            if not isinstance(rows, list) or len(rows) != 4 or any(not isinstance(row, list) or len(row) != 6 for row in rows):
                raise ValueError('請輸入 4 列，每列 6 個符號。')
            self._game.queue_board([list(col) for col in zip(*rows)])
        return self._call(queue)

    def rules(self):
        return {'paylines': C.PAYLINES, 'paytable': {s: [amount(v) for v in values] for s, values in C.PAYTABLE.items()},
                'buffs': C.BUFF_NAMES, 'floors': C.FLOOR_NAMES,
                'weights': C.SYMBOL_WEIGHTS, 'main_multipliers': C.MAIN_MULTIPLIERS,
                'main_upgrade_weights': C.MAIN_UPGRADE_WEIGHTS,
                'initial_floor_weights': C.INITIAL_FLOOR_WEIGHTS, 'elevators': C.ELEVATORS,
                'coin_chance': C.COIN_CHANCE,
                'wheel_rules': {'bonus': {'maximums': C.RING_MAX, 'center': C.WHEEL_CENTER, 'arrow_caps': C.ARROW_CAP},
                                'main': {'maximums': C.RING_MAX, 'center': C.WHEEL_CENTER, 'arrow_caps': C.MAIN_ARROW_CAP}},
                'bonus_buy_costs': C.BONUS_BUY_COSTS}


def main():
    parser = argparse.ArgumentParser(description='WinnerOMart offline prototype')
    parser.add_argument('--smoke', action='store_true', help='Automatically close after verifying the UI bridge')
    args = parser.parse_args()
    import webview
    bridge = Bridge()
    window = webview.create_window('WinnerOMart · 離線遊戲原型',
                                   (Path(__file__).parent / 'web' / 'index.html').as_uri(),
                                   js_api=bridge, width=1360, height=920, min_size=(1000, 740))
    if args.smoke:
        from threading import Event
        smoke_ok = Event()

        def smoke():
            try:
                if window.events.loaded.wait(30):
                    for _ in range(50):
                        if window.evaluate_js('Boolean(window.gameReady)'):
                            window.evaluate_js((Path(__file__).parent / 'tests' / 'ui_smoke.js').read_text(encoding='utf-8-sig'))
                            for _ in range(200):
                                result = window.evaluate_js('window.uiSmokeResult || window.uiSmokeError || null')
                                if result:
                                    print(result, flush=True)
                                    if result == 'UI_FLOW_OK':
                                        smoke_ok.set()
                                    break
                                Event().wait(.1)
                            break
                        Event().wait(.1)
                print('UI_BRIDGE_OK' if smoke_ok.is_set() else 'UI_BRIDGE_FAILED', flush=True)
            finally:
                window.destroy()
        webview.start(smoke)
        if not smoke_ok.is_set():
            raise SystemExit(1)
    else:
        webview.start()


if __name__ == '__main__':
    main()
