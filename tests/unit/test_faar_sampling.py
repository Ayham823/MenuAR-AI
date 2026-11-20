from collections import Counter
import math
import unittest

from ai.faar_sampling import AdaptiveSampler


class SamplingTests(unittest.TestCase):
    def sampler(self, mode='faar', **options):
        return AdaptiveSampler(['common'] * 9 + ['rare'], 47, mode=mode, **options)

    def test_category_mass_interpolates_balanced_and_empirical(self):
        adaptive = self.sampler(exploration=0.2)
        self.assertAlmostEqual(adaptive.category_mass()['rare'], 0.8/2+0.2/10)
        self.assertAlmostEqual(sum(adaptive.probabilities()), 1.0)
        self.assertGreater(Counter(adaptive.draw(1000))[9], 350)
        self.assertAlmostEqual(self.sampler('uniform').category_mass()['rare'], 0.1)

    def test_difficulty_updates_inside_category_and_ablation_removes_equal_mass(self):
        adaptive = self.sampler(momentum=0)
        ablation = self.sampler('faar_no_balance', momentum=0)
        for sampler in (adaptive, ablation):
            sampler.observe([0, 1, 9], [5.0, 0.0, 0.0])
            probabilities = sampler.probabilities()
            self.assertGreater(probabilities[0], probabilities[1])
            self.assertTrue(all(p >= 0.01 for p in probabilities))
            self.assertAlmostEqual(math.fsum(probabilities), 1.0)
        self.assertAlmostEqual(adaptive.category_mass()['rare'], 0.46)
        self.assertLess(ablation.category_mass()['rare'], 0.015)

    def test_duplicate_draws_get_one_order_independent_update(self):
        first, second = self.sampler(momentum=0.5), self.sampler(momentum=0.5)
        first.observe([0, 0, 1], [2.0, 6.0, 3.0])
        second.observe([1, 0, 0], [3.0, 6.0, 2.0])
        self.assertEqual(first.state_dict(), second.state_dict())
        self.assertEqual(first.difficulty[0], 2.5)
        self.assertEqual(first.observations[0], 1)

    def test_checkpoint_replays_future_batches_and_scores(self):
        original = self.sampler()
        original.observe(original.draw(16), [0.3] * 16)
        replacement = AdaptiveSampler(original.categories, 999, mode='faar')
        replacement.load_state_dict(original.state_dict())
        for _ in range(3):
            first, second = original.draw(12), replacement.draw(12)
            self.assertEqual(first, second)
            original.observe(first, [0.2] * 12)
            replacement.observe(second, [0.2] * 12)
        self.assertEqual(original.state_dict(), replacement.state_dict())

    def test_invalid_batches_and_checkpoint_spec_do_not_change_state(self):
        sampler = self.sampler()
        before = sampler.state_dict()
        for indices, losses in (([0], []), ([0, 10], [1, 1]), ([0, 1], [1, float('nan')]), ([1], [-1])):
            with self.subTest(indices=indices, losses=losses), self.assertRaises(ValueError):
                sampler.observe(indices, losses)
            self.assertEqual(sampler.state_dict(), before)
        with self.assertRaises(ValueError):
            sampler.load_state_dict(self.sampler('uniform').state_dict())
        self.assertEqual(sampler.state_dict(), before)

    def test_uniform_controls_keep_distribution_fixed(self):
        sampler = self.sampler('uniform')
        sampler.observe([0, 1, 9], [0.0, 2.0, 6.0])
        self.assertEqual(sampler.probabilities(), [0.1] * 10)
