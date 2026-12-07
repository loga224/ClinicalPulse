import os
import tempfile
import pytest

_runtime = tempfile.TemporaryDirectory(prefix="clinicalpulse-tests-")
os.environ["PULSE_RUNTIME"] = _runtime.name
os.environ["PULSE_ADMIN_PASSWORD"] = "test-only-operational-password"


@pytest.fixture(autouse=True)
def clean_rate_limits():
    from pulse.security import limits
    limits.clear()


def pytest_sessionfinish():
    from pulse.store import engine
    engine.dispose()
    _runtime.cleanup()
