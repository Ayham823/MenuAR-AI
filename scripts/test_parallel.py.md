# Parallel tests

`python -m scripts.test_parallel` runs every module in `tests`, each in its own process, with up to
four at a time. It runs the same tests as `unittest discover -s tests`, which CI still uses. Logs are
in `.local/test-logs`. Use `--workers 2` while an engine is running.
