# Health checks

Checks the database, disk, memory, engine packages against the `pyproject.toml` pins, engine runtimes and saved generation outcomes. A ready engine means its packages match; held and unavailable engines are never shown as ready. The database is opened read-only.
