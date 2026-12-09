"""Experimental lazy DiT dispatch at the actual upstream LM/DiT boundary.

No reconstruction of LM sampling parameters, codes, metadata, or seeds.
Fail closed if the upstream pipeline does not execute the expected boundary.
"""
from functools import wraps


class SequentialDispatch:
    def __init__(self, seed_handler, load_dit, run_dit, lm_ready):
        self.seed_handler = seed_handler
        self.handler = None
        self.calls = 0

        @wraps(seed_handler.generate_music)
        def generate(*args, **kwargs):
            if self.calls or not lm_ready():
                raise RuntimeError("Sequential execution: expected one successful LM phase before DiT")
            self.calls += 1
            self.handler = load_dit()
            return run_dit(self.handler, *args, **kwargs)
        self.generate_music = generate

    def prepare_seeds(self, *args, **kwargs):
        return self.seed_handler.prepare_seeds(*args, **kwargs)

    def __getattr__(self, name):
        if self.handler is None:
            raise AttributeError("Sequential execution: premature DiT access: "+name)
        return getattr(self.handler, name)

    def require_complete(self):
        if self.calls != 1 or self.handler is None:
            raise RuntimeError("Sequential execution: DiT boundary not observed")
