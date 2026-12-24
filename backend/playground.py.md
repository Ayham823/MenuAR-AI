
The Playground runs selected pinned revisions sequentially against one ordered batch. Each private MENUAR_DATA/playground directory retains original and oriented inputs, source hashes, options, logs, timing and failures. Treat complete folders as private local evidence. Interrupted trials remain visible.

Each new trial also records CPU time and peak memory. The measuring wrapper runs beside the historical engine, whose own files stay unchanged. Peak memory covers the engine process, not programs it starts.

The versions come from `configs/engines`; see [engine versions](engine_catalog.py.md). Page reads during a save, or a failed backup, do not stop a trial.
