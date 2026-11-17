"""Keep the user-provided, sanitized gameplay example verifiable."""
import json
from pathlib import Path
import unittest


class ReferenceCaptureTests(unittest.TestCase):
    def test_captured_five_scatter_purchase_contains_complete_bonus(self):
        path = Path(__file__).resolve().parents[1] / 'analysis' / 'printstudios-5s-response.json'
        response = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(response['roundType'], 'demo')
        self.assertEqual(response['betMode'], 5)
        self.assertEqual(response['ba'] / response['correspondingBa'], 442)
        stages = response['allBonusRounds']
        self.assertEqual([len(stage['freespins']) for stage in stages], [6, 6, 6, 10, 6])
        self.assertEqual(sum(stage['bonusTotalWin'] for stage in stages), response['win'])
        spin = stages[0]['freespins'][5]
        self.assertEqual(spin['originalSymbols'][2], ['L4', 'L2', 'L1', 'WI'])
        self.assertIn({'x': 3, 'y': 3}, spin['overlayGrid'])
        self.assertEqual((spin['collectedUnitsBefore'], spin['collectedUnitsAfter']), (4, 5))
        self.assertEqual(spin['symbols'][2], ['WI'] * 4)


if __name__ == '__main__':
    unittest.main()
