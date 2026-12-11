"""This fork's model-scoped launch recipe for the GSQ-RCO-IQ3_XXS build of Qwen4-35B-A3B: the pack README's own verified
command (spec-min-p 0.25, k8v4 + the elastic kv-grow, the prefill head-alias with its mandatory 960 MiB reserve,
adapt-async and the prompt-cache tail) wired into gguf_engine_args behind `model`, the build's run_env row (the seven
bit-exact hybrid-offload entries), the build's KVA pair (gsq_kva_env, the gsq_long_prompts switch's entries) and the
reasoning defaults (effort low, budget 768) - and that every other quant and every call without `model` is unchanged.

The upstream behaviours this guards against regressing: kv_default of another build stays int8, --kv-resident still rides
the generic path at 64K+, the family --spec-min-p stays 0.5 without the build, and no fork entry reaches an Unsloth build.
"""
from __future__ import annotations

import unittest

from strata_control import qwen4_family as F


GSQ = "GSQ-RCO-IQ3_XXS"
RUN_ENV = {"STRATA_EXCHANGE_ROTATE": "1", "STRATA_KQ256": "1", "STRATA_CACHE_MESSAGE_BOUNDARY": "1", "STRATA_KV_PREFETCH": "1",
           "STRATA_TINY_CACHE": "1", "STRATA_CKPT_ASYNC": "1", "STRATA_FILE_RELEASE": "1"}


def value(args: list[str], flag: str) -> str | None:
    return args[args.index(flag) + 1] if flag in args[:-1] else None


class BuildRow(unittest.TestCase):
    def test_the_builds_own_numbers(self):
        self.assertEqual(F.GGUF_QUANTS[GSQ]["spec_min_p"], "0.25")
        self.assertEqual(F.GGUF_QUANTS[GSQ]["kv_default"], "k8v4")
        self.assertEqual(F.gguf_run_env(GSQ), RUN_ENV)
        self.assertEqual(F.gsq_kva_env(GSQ), {"STRATA_KVA": "1", "STRATA_KVA_ANY_MODEL": "1"})
        self.assertEqual(F.gsq_effort_default(GSQ), "low")
        self.assertEqual(F.gsq_reasoning_defaults(GSQ), {"reasoning_budget_tokens": 768})

    def test_every_other_build_is_untouched(self):
        for build in ("UD-Q4_K_XL", "UD-IQ3_XXS", "GSQ-RCO-IQ3_S", "GSQ-RCO-IQ2_S", None):
            self.assertEqual(F.gsq_kva_env(build), {}, build)
            self.assertEqual(F.gsq_reasoning_defaults(build), {}, build)
            self.assertEqual(F.gsq_effort_default(build), F.DEFAULT_EFFORT, build)
        self.assertEqual(F.gguf_run_env("UD-Q4_K_XL"), {})
        self.assertEqual(F.gguf_run_env("GSQ-RCO-IQ3_S"), {"STRATA_SPEC_COST": "1"})
        self.assertEqual(F.kv_default("UD-Q4_K_XL"), "int8", "the generic GGUF default is unchanged")
        self.assertEqual(F.gguf_spec_args(None, build="UD-Q4_K_XL"), ["--spec", "3", "--spec-min-p", "0.5"])


class EngineArgs(unittest.TestCase):
    def test_the_builds_launch_recipe(self):
        """The pack README's own command as gguf_engine_args writes it: k8v4, spec-min-p 0.25, kv-grow (no --kv-resident),
        the head-alias trio with the drafter on, adapt-async 1 and the prompt-cache tail."""
        args = F.gguf_engine_args("/t/trunk40.gguf", "/t/s2.gguf", pack="/t/pack", profile="/t/prof.bin", mtp_rt="/t/mtp-rt",
                                  ctx=131072, vram_gb=6.0, ram_gb=32.0, backend="cuda", model=GSQ)
        self.assertEqual(value(args, "--kv"), "k8v4")
        self.assertEqual(value(args, "--spec-min-p"), "0.25")
        self.assertEqual(value(args, "--spec"), "3")
        self.assertIn("--kv-grow", args)
        self.assertNotIn("--kv-resident", args or [])
        self.assertIn("--prefill-head-alias", args)
        self.assertEqual(value(args, "--short-read"), "0")
        self.assertEqual(args.count("--vram-reserve-mib"), 1, "raised in place, never a second flag")
        self.assertEqual(value(args, "--vram-reserve-mib"), "960")
        self.assertEqual(value(args, "--prefill"), "auto")
        self.assertEqual(value(args, "--adapt-async"), "1")
        self.assertIn("--prompt-cache-tail", args)
        self.assertIn("--mtp", args)

    def test_no_drafter_no_head_alias_but_the_rest_of_the_recipe_stays(self):
        """The head-alias block needs the drafter (docs/PREFILL_HEAD_ALIAS.md: MTP on); the recipe's other flags do not,
        and the reserve stays at the raised 960 (the generic 512 raised in place, exactly one flag)."""
        args = F.gguf_engine_args("/t/trunk40.gguf", "/t/s2.gguf", pack="/t/pack", mtp_rt=None, ctx=131072, backend="cuda", model=GSQ)
        self.assertNotIn("--prefill-head-alias", args)
        self.assertNotIn("--short-read", args or [])
        self.assertEqual(args.count("--vram-reserve-mib"), 1)
        self.assertEqual(value(args, "--vram-reserve-mib"), "960")
        self.assertEqual(value(args, "--prefill"), "auto")
        self.assertEqual(value(args, "--adapt-async"), "1")
        self.assertIn("--prompt-cache-tail", args)
        self.assertIn("--kv-grow", args)

    def test_the_generic_path_is_unchanged_without_the_build(self):
        args = F.gguf_engine_args("/t/trunk40.gguf", "/t/s2.gguf", pack="/t/pack", mtp_rt="/t/mtp-rt", ctx=131072, vram_gb=6.0, ram_gb=32.0, backend="cuda")
        self.assertEqual(value(args, "--spec-min-p"), "0.5")
        self.assertNotIn("--kv-grow", args or [])
        self.assertNotIn("--prefill-head-alias", args or [])
        self.assertNotIn("--adapt-async", args or [])
        self.assertNotIn("--prompt-cache-tail", args or [])
        self.assertEqual(value(args, "--kv-resident"), "8192", "6 GB at 132K: the generic path still streams")
        args = F.gguf_engine_args("/t/trunk40.gguf", "/t/s2.gguf", pack="/t/pack", mtp_rt="/t/mtp-rt", ctx=131072, vram_gb=6.0, ram_gb=32.0, backend="cuda", model="UD-Q4_K_XL")
        self.assertNotIn("--kv-grow", args or [])
        self.assertEqual(value(args, "--kv-resident"), "8192")
        self.assertNotIn("--prefill-head-alias", args or [])

    def test_a_start_that_names_no_kv_gets_the_builds_own(self):
        self.assertEqual(F.kv_default(GSQ), "k8v4")
        args = F.gguf_engine_args("/t/trunk40.gguf", "/t/s2.gguf", ctx=8192, backend="cuda", model=GSQ)
        self.assertEqual(value(args, "--kv"), "k8v4")
        args = F.gguf_engine_args("/t/trunk40.gguf", "/t/s2.gguf", ctx=8192, backend="cuda", model="UD-Q4_K_XL")
        self.assertEqual(value(args, "--kv"), "int8")


class ServeSide(unittest.TestCase):
    def test_the_builds_spec_min_p_rides_a_serve_start(self):
        self.assertEqual(F.mtp_engine_args("/m/rt", "auto", gguf=True, build=GSQ), ["--mtp", "/m/rt", "--spec", "3", "--spec-min-p", "0.25"])
        self.assertEqual(F.mtp_engine_args("/m/rt", "auto", gguf=True), ["--mtp", "/m/rt", "--spec", "3", "--spec-min-p", "0.5"])


if __name__ == "__main__":
    unittest.main()
