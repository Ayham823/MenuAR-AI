# Portable recovery checks

Run `uv run --locked --no-sync python -m unittest discover -s tests -p test_drive_handoff.py -v`.
The checks create a disposable canonical SQLite store. They exercise fresh restore, destination
exclusivity, both digest layers, unexpected ZIP paths, and recovery following interrupted
publication. No Drive account or real-food files are needed.
