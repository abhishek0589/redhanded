"""Run as a script (not under pytest), since the code under test is pytest itself."""

import jax.numpy as jnp
import pytest

assert jnp.array(42) == pytest.approx(jnp.array(42), rel=1e-3)
print("ok")
