"""with_pascal_speed_env: the GTX 10-series (Pascal) speed set for Qwen4-35B-A3B CUDA starts.

The rules: another family's config, another backend or a card that is not Pascal changes nothing; the whole set lands for the
family on a Pascal card; one hand-set name (the person's own value, 0 included, or the run config's env) stops the whole set,
so a hand-set value never meets a default; and the set matches the Expert-settings switch of the app and the Terminal's Advanced
table (strata_control/speed_switches.py faster_pascal_answers, whose Off writes these names with 0), so the switch's On and the
engine-start default cannot drift apart.

    python -m pytest serve/test_pascal_speed_env.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

TERMINAL = Path(__file__).resolve().parents[1]
for _p in (TERMINAL, TERMINAL / "serve"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import qwen4_kind
from strata_control import speed_switches

QWEN4 = {"arch": "qwen4exp_q4_lite", "backend": "cuda"}
OTHER = {"arch": None, "backend": "cuda"}
PASCAL_GPUS = [{"name": "GeForce GTX 1060 6GB", "vendor": "nvidia", "vram_gb": 6.0}]
NEWER_GPUS = [{"name": "GeForce RTX 4070", "vendor": "nvidia", "vram_gb": 12.0}]


class PascalSpeedEnv(unittest.TestCase):
    def test_the_whole_set_for_the_family_on_a_pascal_card(self):
        env = qwen4_kind.with_pascal_speed_env(dict(QWEN4), {}, pascal=True, announce=False)
        self.assertEqual(env, qwen4_kind.PASCAL_SPEED_ENV)

    def test_nothing_for_another_family_or_another_backend(self):
        self.assertEqual(qwen4_kind.with_pascal_speed_env(dict(OTHER), {}, pascal=True, announce=False), {})
        self.assertEqual(qwen4_kind.with_pascal_speed_env({"arch": "qwen4exp_q4_lite", "backend": "hip"}, {}, pascal=True, announce=False), {})

    def test_a_hand_set_name_stops_the_whole_set(self):
        for hand in ({"STRATA_KQ256": "0"}, {"STRATA_QSA_ROWS": "7"}, {"STRATA_FILE_RELEASE": "1"}):
            env = qwen4_kind.with_pascal_speed_env(dict(QWEN4), dict(hand), pascal=True, announce=False)
            self.assertEqual(env, hand)

    def test_not_a_pascal_card_changes_nothing(self):
        self.assertEqual(qwen4_kind.with_pascal_speed_env(dict(QWEN4), {}, pascal=False, announce=False), {})

    def test_the_set_matches_the_speed_switch(self):
        sw = speed_switches.BY_ID["faster_pascal_answers"]
        self.assertEqual(sw.default, "on")
        self.assertEqual({name for name, _ in sw.env}, set(qwen4_kind.PASCAL_SPEED_ENV))
        self.assertTrue(all(value == "0" for _, value in sw.env))     # the entries the switch writes when it is turned off

    def test_the_switch_applies_to_the_family_on_a_pascal_cuda_card_only(self):
        self.assertTrue(speed_switches.applies("faster_pascal_answers", QWEN4, PASCAL_GPUS, "cuda"))
        self.assertFalse(speed_switches.applies("faster_pascal_answers", {"arch": "qwen4exp_q4_lite", "backend": "hip"}, PASCAL_GPUS, "hip"))
        self.assertFalse(speed_switches.applies("faster_pascal_answers", QWEN4, NEWER_GPUS, "cuda"))
        self.assertFalse(speed_switches.applies("faster_pascal_answers", OTHER, PASCAL_GPUS, "cuda"))

    def test_the_switch_off_state_is_a_real_off(self):
        env = speed_switches.set_switch({}, "faster_pascal_answers", False)
        self.assertEqual({name: value for name, value in env.items()}, {name: "0" for name in qwen4_kind.PASCAL_SPEED_ENV})
        left = qwen4_kind.with_pascal_speed_env(dict(QWEN4), dict(env), pascal=True, announce=False)   # the 0s reach the engine
        self.assertEqual(left, env)


if __name__ == "__main__":
    unittest.main()
