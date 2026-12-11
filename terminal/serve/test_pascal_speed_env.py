"""with_pascal_speed_env: the GTX 10-series (Pascal) speed set for Qwen4-35B-A3B CUDA starts.

The rules: another family's config, another backend or a card that is not Pascal changes nothing; the whole set lands for the
family on a Pascal card; one hand-set name (the person's own value, 0 included, or the run config's env) stops the whole set,
so a hand-set value never meets a default; and the set matches the Expert-settings switch of the app and the Terminal's Advanced
table (strata_control/speed_switches.py gsq_hybrid_speed, this build's own switch whose On writes its entries with 1 and whose Off
removes them, and whose names the engine-start set shares), so the switch's On and the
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
        sw = speed_switches.BY_ID["gsq_hybrid_speed"]
        self.assertEqual(sw.default, "off")                             # the fork's setup writes the entries for this build; the switch's own default is Off
        for name, value in sw.env:
            self.assertEqual(value, "1")
            if name in qwen4_kind.PASCAL_SPEED_ENV:                     # a name the engine-start set shares cannot drift from it
                self.assertEqual(qwen4_kind.PASCAL_SPEED_ENV[name], value)
        self.assertIn("STRATA_TINY_CACHE", {name for name, _ in sw.env})  # the build's switch also carries the run_env-only entry

    def test_the_switch_applies_to_this_build_only(self):
        gsq = {"model_name": "Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002", "arch": "qwen4exp_q4_lite", "backend": "cuda"}
        self.assertTrue(speed_switches.applies("gsq_hybrid_speed", gsq, PASCAL_GPUS, "cuda"))
        self.assertTrue(speed_switches.applies("gsq_hybrid_speed", gsq, NEWER_GPUS, "cuda"))   # the scope is the build, not the card
        self.assertFalse(speed_switches.applies("gsq_hybrid_speed", {"model_name": "Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002", "arch": "qwen4exp_q4_lite", "backend": "hip"}, PASCAL_GPUS, "hip"))
        self.assertFalse(speed_switches.applies("gsq_hybrid_speed", {"model_name": "Qwen4-35B-A3B-IQ3_XXS", "arch": "qwen4exp_q4_lite", "backend": "cuda"}, PASCAL_GPUS, "cuda"))

    def test_the_switch_on_state_meets_the_engine_start_set(self):
        env = speed_switches.set_switch({}, "gsq_hybrid_speed", True)
        self.assertEqual(env, {name: "1" for name, _ in speed_switches.BY_ID["gsq_hybrid_speed"].env})
        left = qwen4_kind.with_pascal_speed_env(dict(QWEN4), dict(env), pascal=True, announce=False)
        self.assertEqual(left, env)     # the build's entries satisfy the engine-start guard: the card set adds nothing on top, so the two cannot drift apart


if __name__ == "__main__":
    unittest.main()
