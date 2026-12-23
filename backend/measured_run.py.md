# Measured engine run

Runs a module in the current process and saves wall time, CPU time and peak memory. The generation runner uses it and copies the values to `run.json`. Child processes such as Blender are not included. A killed run has no measurement.
