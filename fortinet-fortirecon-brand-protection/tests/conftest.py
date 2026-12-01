"""
Copyright start
MIT License
Copyright (c) 2025 Fortinet Inc
Copyright end

Pytest collection guard.

tests/test_operations.py depends on the FortiSOAR-internal 'testframework'
package (testframework.conftest, testframework.helpers.test_helpers), which
is only available inside the FortiSOAR CI environment. When that package is
absent (e.g. standalone runs of this repository), collecting that module
aborts the entire pytest run with a ModuleNotFoundError before any test can
execute. Skip collecting it in that case so the rest of the suite
(test_update_status_body_format.py and any future standalone tests) runs.

When 'testframework' IS importable, nothing is ignored and the module
collects exactly as before.
"""

try:
    import testframework  # noqa: F401
except ImportError:
    collect_ignore = ["test_operations.py"]
