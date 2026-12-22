#!/usr/bin/env python3
"""第⑤步定采购成本的测试:不联网、不调模型、不花配额。

  python3 -m unittest discover -s tests

例子里的价格、件数全是自编的,只用来验规则。
"""
import contextlib
import io
import itertools
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import price1688  # noqa: E402
from lib import core  # noqa: E402

FX = 7.0
ASK = '询盘先核一套几件'


def v020(pick, price_usd, tier, pack, fx):
    """v0.2.0 的算法,只用来对照:乘出来超过售价 80% 就改认成整套价(要去掉的正是这一句),其余不变。"""
    rev = price_usd * fx
    lo, hi = core.tiers()[tier]['band']
    if not pick:
        return round(rev * hi, 2), f'推算(区间上限·{tier})'
    cost, src = pick, '1688实价'
    if pack > 1:
        whole = pick * pack
        cost, src = (whole, f'1688单件×{pack}件装') if whole <= rev * 0.8 else (pick, '1688按整套价')
    if lo * 0.5 <= cost / rev <= hi * 1.5:
        return round(cost, 2), src
    return round(rev * hi, 2), f'推算(区间上限·{tier})'


class PurchaseCost(unittest.TestCase):
    def test_unit_price_is_never_the_set_price(self):
        """12 件装、单件 ¥15、售价 $20(¥140):一套要 ¥180,比售价还高,不许只记 ¥15。"""
        for tier in ('轻小低客单配件', '小件家居收纳五金', '多件套批量包'):      # 旧规则下这三档会记成 ¥15
            self.assertEqual(v020(15, 20, tier, 12, FX), (15, '1688按整套价'), tier)
            cost, src, notes = core.purchase_cost(15, 20, tier, 12, FX)
            self.assertEqual((cost, src), (round(140 * core.tiers()[tier]['band'][1], 2), f'推算(区间上限·{tier})'), tier)
            self.assertTrue(any(ASK in n for n in notes), notes)

    def test_total_inside_band_is_kept(self):
        """大件重货的区间宽到 97.5%:乘出来超过 80% 但还在区间里,就按乘出来的记,照样提醒。"""
        cost, src, notes = core.purchase_cost(75, 25, '大件重货', 2, FX)                # 售价 ¥175,一套 ¥150=86%
        self.assertEqual((cost, src), (150, '1688单件×2件装'))
        self.assertEqual(len(notes), 1)
        self.assertIn(ASK, notes[0])

    def test_reminder_only_when_over_80_percent(self):
        self.assertEqual(core.purchase_cost(2, 20, '多件套批量包', 12, FX), (24, '1688单件×12件装', []))
        self.assertEqual(core.purchase_cost(15, 20, '多件套批量包', 1, FX), (15, '1688实价', []))

    def test_no_verified_price(self):
        cost, src, notes = core.purchase_cost(None, 20, '多件套批量包', 12, FX)
        self.assertEqual((cost, src), (39.2, '推算(区间上限·多件套批量包)'))
        self.assertIn('没有核对通过', notes[0])

    def test_everything_else_unchanged(self):
        """网格对照:只有「多件装且乘出来超过售价 80%」会变,其余和 v0.2.0 一样。"""
        changed = same = 0
        for pick, price, tier, pack in itertools.product((None, 0.6, 3, 7.9, 15, 42, 88), (5.99, 12.9, 20, 45, 89),
                                                         core.tiers(), (1, 2, 4, 12, 24, 100)):
            at = (pick, price, tier, pack)
            cost, src, notes = core.purchase_cost(pick, price, tier, pack, FX)
            over = bool(pick) and pack > 1 and pick * pack > price * FX * 0.8
            self.assertNotIn('整套价', src, at)
            self.assertEqual(any(ASK in n for n in notes), over, at)
            if over:
                changed += 1
                cap = price * FX * core.tiers()[tier]['band'][1]
                self.assertGreaterEqual(cost + 0.01, min(pick * pack, cap), at)          # 不许低于「一套的价」和「区间上限」里小的那个
            else:
                same += 1
                self.assertEqual((cost, src), v020(pick, price, tier, pack, FX), at)
        self.assertGreater(changed, 100)
        self.assertGreater(same, 100)


class CommandLine(unittest.TestCase):
    def test_reminder_reaches_the_user(self):
        """从候选走到结果:搜索和核对用假数据顶替,看成本和提醒有没有打印出来、写进 result.json。"""
        fact = {'material': '塑料硅胶橡胶', 'size_class': '轻小', 'powered': False, 'fragile': False, 'kit': False,
                'pack_count': 12, 'evidence': '12 Pack', 'note': ''}
        tier = core.tier_from_facts(fact)
        facts = (fact, tier, 12, core.tiers()[tier]['band'], [])
        offer = {'offerId': '000000000001', '标题': '示例货盘', '价格': 15.0, '链接': 'https://detail.1688.com/offer/000000000001.html'}

        def judge(_need, cands):
            for c in cands:
                c.update({'核对': '通过', '核对理由': '示例'})

        with tempfile.TemporaryDirectory() as out, mock.patch.object(core, 'judge', judge), \
                mock.patch.object(price1688.sf, 'detail', lambda oid, *_: dict(offer, 首单档价=15.0)), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            args = SimpleNamespace(cmd='find', out=out, qty=100, detail=3, price=20.0, fx=FX)
            cost = price1688.run(args, [offer], '示例需求 12 件装', facts)['采购成本']
            with open(os.path.join(out, 'result.json'), encoding='utf-8') as fp:
                saved = json.load(fp)['采购成本']
        self.assertEqual((cost['采购成本(元)'], cost['来源'], cost['件数']), (39.2, '推算(区间上限·多件套批量包)', 12))
        self.assertEqual(saved['说明'], cost['说明'])
        self.assertIn(ASK, said.getvalue())


if __name__ == '__main__':
    unittest.main()
