"""Dependency guard: fail with a clear message instead of ImportError tracebacks."""
def safe_import_ml():
    try:
        import joblib  # noqa: F401
        import sklearn  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            "ML extras not installed. Run: pip install -r backend/requirements-ml.txt"
        ) from exc
    import joblib
    import sklearn
    return sklearn, joblib
