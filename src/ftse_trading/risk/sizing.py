"""Position weights from expected loss. The settings are chosen on validation in M6."""

import numpy as np


def weights(
    expected_loss: np.ndarray, target_loss: float, cap: float, avoid_above: float
) -> np.ndarray:
    """Weight is `cap` while expected loss is at most `target_loss`, then falls in proportion.

    Zero at or above `avoid_above`.
    """
    scaled = cap * np.minimum(1.0, target_loss / np.maximum(expected_loss, 1e-12))
    return np.where(expected_loss >= avoid_above, 0.0, scaled)
