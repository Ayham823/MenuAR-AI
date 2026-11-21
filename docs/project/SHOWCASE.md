# MenuAR AI project showcase

The presentation opens with three recorded exhibits: the original-image
TripoSR result, the preprocessed-input result and the synthetic adaptive
sampling pilot. Open any exhibit for its input, visual output, development step,
method, metrics and provenance. Reconstruction pages show the original image,
reproduced RGB preprocessing and the recorded GLB in that order. The comparison
page places both recorded GLBs side by side. Each exhibit detail includes a QR
code for that specific evidence page.
The rendered mesh stills illustrate the output. The viewer lets the audience
rotate a model when WebGL and the module host are available.

## Build and serve

From the showcase checkout in Ubuntu, use the existing research environment
with Pillow, NumPy and Trimesh. Add the same QR package used by the backend
to a local dependency directory when needed:

```bash
MENUAR_ROOT=/home/win11/MenuAR-AI
"$MENUAR_ROOT/.venv/bin/python" -m pip install --target "$MENUAR_ROOT/.local/showcase-deps" qrcode==8.2
PYTHONPATH="$MENUAR_ROOT/.local/showcase-deps" "$MENUAR_ROOT/.venv/bin/python" \
  tools/project_control/showcase/build_showcase.py \
  --run-root "$MENUAR_ROOT/.local" --output /tmp/menuar-showcase \
  --base-url http://127.0.0.1:8472/
python3 -m http.server 8472 --bind 127.0.0.1 --directory /tmp/menuar-showcase
```

Use a new output directory. For phone QR scans use the actual directory URL
reachable from the phone. Match the URL to the address bound by the host
server, and regenerate if it changes. Serve only the generated directory.
The exhibit pages contain the selected, reviewed development outputs. Keep
the build output, raw datasets, private task data and credentials out of Git.

The three input locations come from the recorded original-image reconstruction,
preprocessing comparison and adaptive sampling pilot. Follow the [reproduction guide](https://github.com/Ayham823/MenuAR-AI/blob/13bf5d2f3c913c866a25279f2d2cc9e5cb27b90f/docs/research/EXPERIMENT_PROTOCOL.md)
and associated setup to obtain missing artifacts. The page cites the official
TripoSR fixture. Its original capture provenance is undocumented. The preprocessing
display compares inputs and outcomes descriptively. The adaptive sampling exhibit reports
a synthetic experiment without claiming food reconstruction quality.

The device section links to the recorded desktop QR checks and the open physical
device tests. Add an actual recording after a phone run and link its device,
software version, date and observation to the matching GitHub issue. An
experiment is ready to close after its measured outputs, image or applicable
recording, configuration and independent review are attached to the issue.
