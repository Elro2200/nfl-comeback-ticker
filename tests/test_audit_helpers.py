#!/usr/bin/env python3
"""
Unit tests for causal math, live-spread inversion, power-vig pricing, and JS/Python
feature parity inside audit/run_retro_audit_2024_2026.py (runs with stdlib only).
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'audit'))
import run_retro_audit_2024_2026 as aud


class TestAuditHelpers(unittest.TestCase):
    def test_norm_abbr(self):
        self.assertEqual(aud.norm_abbr('LA'), 'LAR')
        self.assertEqual(aud.norm_abbr('WSH'), 'WAS')
        self.assertEqual(aud.norm_abbr('KC'), 'KAN')
        self.assertEqual(aud.norm_abbr('JAC'), 'JAX')

    def test_strictly_causal_qb_epa_zero_leakage(self):
        base_rows = [
            {'season': 2024, 'week': 1, 'qb': 'J.Allen', 'dropbacks': 40, 'epa_sum': 12.0},
            {'season': 2024, 'week': 2, 'qb': 'J.Allen', 'dropbacks': 40, 'epa_sum': -15.0},
            {'season': 2024, 'week': 3, 'qb': 'J.Allen', 'dropbacks': 35, 'epa_sum': 8.0},
            {'season': 2025, 'week': 1, 'qb': 'J.Allen', 'dropbacks': 30, 'epa_sum': 10.0},
            {'season': 2025, 'week': 1, 'qb': 'D.Lock', 'dropbacks': 18, 'epa_sum': 9.0},
        ]
        alt_rows = [dict(r) for r in base_rows]
        alt_rows[1]['epa_sum'] = +40.0  # Massive Week 2 swing must not affect Week 1 or Week 2 prior!

        c1, latest = aud.compute_causal_qb_epa_lookup(base_rows)
        c2, _ = aud.compute_causal_qb_epa_lookup(alt_rows)

        self.assertNotIn((2024, 1, 'J.Allen'), c1)
        self.assertEqual(c1[(2024, 2, 'J.Allen')], c2[(2024, 2, 'J.Allen')])
        self.assertNotEqual(c1[(2024, 3, 'J.Allen')], c2[(2024, 3, 'J.Allen')])
        # Small-sample backup (<40 weighted dropbacks) must not dominate latest export
        self.assertNotIn('D.Lock', latest)
        self.assertIn('J.Allen', latest)

    def test_vegas_fair_live_spread_and_power_vig(self):
        self.assertAlmostEqual(aud.vegas_fair_live_spread(50.0, 1800), 0.0, places=2)
        sp_dog = aud.vegas_fair_live_spread(30.0, 1800)
        self.assertGreater(sp_dog, 4.0)
        self.assertLess(sp_dog, 6.0)
        sp_fav = aud.vegas_fair_live_spread(70.0, 1800)
        self.assertAlmostEqual(sp_dog, -sp_fav, places=2)

        # Power vig imposes higher relative vig on longshots than proportional overround
        q_dog = aud.power_vig_implied_prob(0.25, 0.07)
        q_fav = aud.power_vig_implied_prob(0.75, 0.07)
        self.assertAlmostEqual(q_dog + q_fav, 1.07, places=4)
        self.assertGreater(q_dog, 0.25 * 1.07)

    def test_timing_and_viability_parity(self):
        self.assertEqual(aud.classify_timing_v32(False, False, 3, 600, 0, 3, 8, 70), 'OPTIMAL_DEF_STOP')
        self.assertEqual(aud.classify_timing_v32(False, False, 3, 600, 0, 1, 10, 14), 'WAIT_OPP_DRIVING')
        self.assertEqual(aud.classify_timing_v32(False, True, 3, 600, 0, 1, 10, 75), 'OPTIMAL_POSS_FLIP')
        self.assertEqual(aud.classify_timing_v32(False, True, 4, 120, 0, 2, 6, 40), 'OPTIMAL_BREAK')

        score_good, _ = aud.compute_viability_v32(
            cap_index=9.0, qb_epa=0.14, sacks_allowed=1, ypp_diff=1.5, t_3pct=55, l_3pct=35,
            to_diff=-2, has_rz_data=True, t_rzpct=33, pre_spread_trail=-6.0, is_div=True,
            is_home_dog=True, adverse_wx=False, in_window=True, in_deficit=True, deficit=7, qtr=3, qsec=600
        )
        score_bad, _ = aud.compute_viability_v32(
            cap_index=5.8, qb_epa=-0.07, sacks_allowed=5, ypp_diff=-1.5, t_3pct=25, l_3pct=55,
            to_diff=-2, has_rz_data=True, t_rzpct=33, pre_spread_trail=+7.0, is_div=False,
            is_home_dog=False, adverse_wx=True, in_window=True, in_deficit=True, deficit=17, qtr=4, qsec=180
        )
        self.assertGreater(score_good, 80)
        self.assertLess(score_bad, 35)

    def test_causal_team_rally_priors_zero_leakage(self):
        rows = [
            {'season': 2024, 'week': 1, 'team': 'BUF', 'dropbacks': 35, 'epa_sum': 14.0, 'expl_sum': 6.0, 'sack_sum': 1.0},
            {'season': 2024, 'week': 2, 'team': 'BUF', 'dropbacks': 35, 'epa_sum': -12.0, 'expl_sum': 1.0, 'sack_sum': 6.0},
            {'season': 2024, 'week': 3, 'team': 'BUF', 'dropbacks': 30, 'epa_sum': 8.0, 'expl_sum': 4.0, 'sack_sum': 2.0},
        ]
        alt = [dict(r) for r in rows]
        alt[1]['epa_sum'] = +30.0
        c1, latest = aud.compute_causal_team_rally_priors(rows)
        c2, _ = aud.compute_causal_team_rally_priors(alt)
        self.assertNotIn((2024, 1, 'BUF'), c1)
        self.assertEqual(c1[(2024, 2, 'BUF')], c2[(2024, 2, 'BUF')])
        self.assertNotEqual(c1[(2024, 3, 'BUF')], c2[(2024, 3, 'BUF')])
        self.assertIn('BUF', latest)
        self.assertGreaterEqual(latest['BUF']['index'], 4.5)
        self.assertLessEqual(latest['BUF']['index'], 9.8)

    def test_sync_priors_idempotent_and_preserves_aliases(self):
        scripts_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts')
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import json
        import sync_priors as sp

        with open(sp.DEFAULT_EXPORT, 'r', encoding='utf-8') as f:
            exp = json.load(f)
        with open(sp.DEFAULT_HTML, 'r', encoding='utf-8') as f:
            html = f.read()

        synced = sp.sync_html_with_export(html, exp)
        self.assertEqual(synced, html, 'Comeback_Ticker_v3_2.html should be strictly synced with model_export_v3_2.json')
        self.assertIn("'Brock Purdy'", synced)
        self.assertIn("'Josh Allen'", synced)
        if os.path.exists(sp.DEFAULT_PAGES_HTML):
            with open(sp.DEFAULT_PAGES_HTML, 'r', encoding='utf-8') as f:
                pages_html = f.read()
            self.assertEqual(
                sp.sync_html_with_export(pages_html, exp),
                pages_html,
                'docs/index.html should be strictly synced with model_export_v3_2.json'
            )


if __name__ == '__main__':
    unittest.main(verbosity=2)
