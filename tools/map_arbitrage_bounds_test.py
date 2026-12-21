"""Three offline regressions: cover search, cartridge bounds and recognition-only names."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'agent'))
from utils.arbitrage_cartridge import DEFAULT_CONFIG, cartridge_identity, valid_number
from utils.ocr_item_name import resolve_ocr_name


class MapArbitrageBoundsTests(unittest.TestCase):
    def test_map_bounded_no_threshold_change(self):
        g = json.loads((ROOT / 'assets/resource/base/pipeline/Global.json').read_text())
        for node, cap in [('Global_BackToPve_PVEBookSwipe_Lift', 12),
                          ('Global_BackToPve_PVEBookSwipe', 10)]:
            self.assertEqual(g[node]['max_hit'], cap)
            self.assertNotIn('on_error', g[node])
        tp3 = g['Global_BackToPve_CardMenu_Tp3']
        self.assertEqual({k: v for k, v in tp3.items() if k != 'desc'}, {
            'recognition': 'TemplateMatch', 'roi': [109, 365, 226, 164],
            'template': ['pve1.png'],
            'next': ['[Anchor]BackToPack_Regress', '[Anchor]BackToPack']})
        self.assertEqual(g['Global_BackToPve_CardMenu_Tp2']['next'],
                         ['Global_BackToPve_CardMenu_Tp3',
                          '[JumpBack]Global_BackToPve_PVEBookSwipe_Lift'])

    def test_character_and_story_boundaries(self):
        for n in ('13', '14', '16', '17', '19'):
            self.assertTrue(valid_number(n, 'character', DEFAULT_CONFIG), n)
        self.assertTrue(valid_number('20', 'story', DEFAULT_CONFIG))
        for n, kind in [('20', 'character'), ('21', 'story'), ('8', 'event'), ('1', 'manager')]:
            self.assertFalse(valid_number(n, kind, DEFAULT_CONFIG))
        self.assertEqual(cartridge_identity('角色游戏卡16'), ('character', '16'))
        a = json.loads((ROOT / 'assets/resource/base/pipeline/Arbitrage.json').read_text())
        self.assertEqual(a['Arbitrage_Sell_Cart_RescueNum']['attach']['number_ranges'],
                         DEFAULT_CONFIG['number_ranges'])
        self.assertEqual(DEFAULT_CONFIG['number_ranges'],
                         {'story': [1, 20], 'character': [1, 19], 'event': [1, 7], 'manager': []})

    def test_six_names_confirmed_exact(self):
        shops = json.loads((ROOT / 'agent/data/arbitrage_shop_catalog.json').read_text())
        for name in ('黄色史莱姆', '蓝色史莱姆', '红色史莱姆',
                     '普通招募契约书', '高级招募契约书', '顶级招募契约书'):
            result = resolve_ocr_name(name, 1.0)
            self.assertTrue(result['confirmed'], (name, result))
            self.assertEqual(result['name'], name)
            self.assertEqual(result['basis'], 'exact')
            self.assertFalse(any(name in shop['items'] for shop in shops['cartridges'].values()))
        self.assertFalse(resolve_ocr_name('不存在的商品xyz', 1.0)['confirmed'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
