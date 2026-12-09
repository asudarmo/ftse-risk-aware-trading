"""Position weights from expected loss. The settings are chosen on validation in M6."""

import numpy as np


def weights(
    expected_loss: np.ndarray, target_loss: float, cap: float, avoid_above: float
) -> np.ndarray:
    """Weight falls as expected loss rises, up to `cap`. Zero at or above `avoid_above`."""
    scaled = np.minimum(cap, target_loss / np.maximum(expected_loss, 1e-12))
    return np.where(expected_loss >= avoid_above, 0.0, scaled)
