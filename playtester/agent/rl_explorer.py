"""Runs the trained ML-Agents explorer policy (explorer.onnx) from Python with onnxruntime.

The policy is trained with `mlagents-learn config/explorer_ppo.yaml` on vector observations
only (Unity launched with -nocamera). At playtest time the agent calls it as a tool to cover
ground fast; if no model exists yet, the heuristic explorer is used instead.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np


class RLExplorer:
    def __init__(self, model_path: str = "models/explorer.onnx"):
        import onnxruntime as ort

        self.session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
        self.inputs = {i.name: i for i in self.session.get_inputs()}
        outs = [o.name for o in self.session.get_outputs()]
        self.output = "deterministic_discrete_actions" if "deterministic_discrete_actions" in outs else "discrete_actions"

    @staticmethod
    def available(model_path: str = "models/explorer.onnx") -> bool:
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            return False
        return Path(model_path).exists()

    def act(self, state: dict, coverage=None) -> int:
        vec = np.asarray(state.get("vector", []), dtype=np.float32)[None, :]
        feed = {"obs_0": vec}
        if "action_masks" in self.inputs:
            feed["action_masks"] = np.ones((1, 8), dtype=np.float32)
        out = self.session.run([self.output], feed)[0]
        return int(np.asarray(out).reshape(-1)[0])
