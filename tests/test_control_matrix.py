"""Check the teaching example against the actual pre-solve SciPy matrices."""

import numpy as np

from batteryflex import dispatch
from batteryflex.ui.control_matrix import four_steps


def test_dispatch_matrix_shapes(monkeypatch):
    original = dispatch.milp
    dimensions = []

    def capture(cost, **kwargs):
        rows = kwargs["constraints"]
        equal = np.count_nonzero(rows.lb == rows.ub)
        dimensions.append((*rows.A.shape, equal, sum(kwargs["integrality"])))
        return original(cost, **kwargs)

    monkeypatch.setattr(dispatch, "milp", capture)
    actions, states, trace = four_steps()
    assert dimensions == [
        (147, 158, 45, 44),
        (114, 121, 35, 33),
        (81, 84, 25, 22),
        (48, 47, 15, 11),
    ]
    np.testing.assert_allclose(-actions.sum(axis=1), 10, atol=1e-7)
    np.testing.assert_allclose(states[0], 9)
    np.testing.assert_allclose(
        sum(trace[0]["predicted_weighted_terms"]), 0.35 + 0.1 * (20 / 0.95 - 20), atol=1e-6
    )
