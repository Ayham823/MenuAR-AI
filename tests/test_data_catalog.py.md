# Local data catalog tests

Run `python -m unittest discover -s tests -p test_data_catalog.py` with the
locked environment. Disposable stores exercise content identity, scoped job
links, drift, duplicate and missing files, schema rebuild, legacy metadata,
SQLite integrity, immutable receipts and link refusal. No Drive access.
