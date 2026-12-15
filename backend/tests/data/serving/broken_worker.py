"""A worker class whose module cannot be imported, for the real-server tests
(tests/test_startup.py): gunicorn must stop at start, loudly."""

raise ImportError("a module the worker class needs is not installed")
