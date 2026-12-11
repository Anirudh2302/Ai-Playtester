import random

from ..env.base import ACTIONS


class RandomPolicy:
    """Baseline: uniformly random inputs, same oracles."""

    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)

    def act(self, state, coverage=None) -> int:
        return self.rng.randrange(len(ACTIONS))
