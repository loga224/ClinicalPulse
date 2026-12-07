import os
import tempfile

_runtime = tempfile.TemporaryDirectory(prefix="clinicalpulse-tests-")
os.environ["PULSE_RUNTIME"] = _runtime.name
os.environ["PULSE_ADMIN_PASSWORD"] = "test-only-operational-password"


def pytest_sessionfinish():
    from pulse.store import engine
    engine.dispose()
    _runtime.cleanup()
