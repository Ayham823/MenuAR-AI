"""Deterministic uniform and adaptive sampling for development experiments."""

from collections import Counter, defaultdict
import math
import random


class AdaptiveSampler:
    """Track training losses by sample and allocate probability by category."""

    def __init__(self, categories, seed, *, mode, momentum=0.8, exploration=0.1, difficulty_floor=1e-4):
        self.categories = tuple(categories)
        if not self.categories or any(not isinstance(category, str) or not category for category in self.categories):
            raise ValueError('categories must contain nonempty labels')
        if mode not in {'uniform', 'faar', 'faar_no_balance'}:
            raise ValueError(f'unsupported sampling mode: {mode}')
        if not 0 <= momentum < 1 or not 0 < exploration <= 1:
            raise ValueError('invalid momentum or exploration')
        if not math.isfinite(difficulty_floor) or difficulty_floor <= 0:
            raise ValueError('difficulty_floor must be positive and finite')
        self.mode = mode
        self.momentum = momentum
        self.exploration = exploration
        self.floor = difficulty_floor
        self.rng = random.Random(seed)
        self.difficulty = [1.0] * len(self.categories)
        self.observations = [0] * len(self.categories)

    def probabilities(self):
        count = len(self.categories)
        if self.mode == 'uniform':
            return [1 / count] * count
        scores = [max(score, self.floor) for score in self.difficulty]
        if self.mode == 'faar':
            groups = defaultdict(list)
            for index, category in enumerate(self.categories):
                groups[category].append(index)
            base = [0.0] * count
            for members in groups.values():
                total = math.fsum(scores[index] for index in members)
                for index in members:
                    base[index] = (scores[index] / total) / len(groups)
        else:
            total = math.fsum(scores)
            base = [score / total for score in scores]
        return [(1-self.exploration)*probability + self.exploration/count for probability in base]

    def draw(self, count):
        if type(count) is not int or count < 1:
            raise ValueError('batch count must be a positive integer')
        return self.rng.choices(range(len(self.categories)), weights=self.probabilities(), k=count)

    def observe(self, indices, losses):
        indices, losses = list(indices), list(losses)
        if len(indices) != len(losses):
            raise ValueError('indices and losses must have the same length')
        grouped = defaultdict(list)
        for index, loss in zip(indices, losses):
            if type(index) is not int or not 0 <= index < len(self.categories):
                raise ValueError('observations must identify a training sample')
            if not math.isfinite(loss) or loss < 0:
                raise ValueError('training loss must be finite and nonnegative')
            grouped[index].append(loss)
        if self.mode == 'uniform':
            return
        means = {index: math.fsum(loss / len(values) for loss in values) for index, values in grouped.items()}
        for index, mean in means.items():
            self.difficulty[index] = self.momentum*self.difficulty[index] + (1-self.momentum)*mean
            self.observations[index] += 1

    def category_mass(self):
        totals = dict.fromkeys(Counter(self.categories), 0.0)
        for category, probability in zip(self.categories, self.probabilities()):
            totals[category] += probability
        return totals

    def state_dict(self):
        return {'spec': [list(self.categories), self.mode, self.momentum, self.exploration, self.floor],
                'difficulty': self.difficulty.copy(), 'observations': self.observations.copy(),
                'rng': self.rng.getstate()}

    def load_state_dict(self, state):
        if state['spec'] != self.state_dict()['spec']:
            raise ValueError('sampler checkpoint does not match the current training pool or policy')
        difficulty, observations = state['difficulty'], state['observations']
        if (len(difficulty) != len(self.categories) or len(observations) != len(self.categories)
                or any(not math.isfinite(value) or value < 0 for value in difficulty)
                or any(type(value) is not int or value < 0 for value in observations)):
            raise ValueError('invalid sampler state')
        self.rng.setstate(state['rng'])
        self.difficulty, self.observations = list(difficulty), list(observations)
