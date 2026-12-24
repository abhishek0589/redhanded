import os
import sys


def test_import_on_platform_without_geteuid(monkeypatch):
    # Pyodide's os module has getuid but no geteuid.
    monkeypatch.delattr(os, "geteuid", raising=False)
    for name in [m for m in sys.modules if m == "platformdirs" or m.startswith("platformdirs.")]:
        monkeypatch.delitem(sys.modules, name)
    import platformdirs  # noqa: F401
    import platformdirs.unix  # noqa: F401
