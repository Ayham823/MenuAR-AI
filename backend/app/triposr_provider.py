"""Run the existing offline TripoSR baseline in its research environment."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


class TripoSRProvider:
    name = 'triposr'

    def __init__(self, python: Path, runtime: Path, assets: Path, timeout: int = 300):
        # Keep the venv's invocation path, even when its python is a symlink.
        self.python = python.absolute()
        self.runtime = runtime.resolve()
        self.assets = assets.resolve()
        self.timeout = timeout
        if timeout <= 0 or not self.python.is_file() or not os.access(self.python, os.X_OK):
            raise ValueError('TripoSR requires an executable Python and a positive timeout')
        required = (
            self.runtime / 'ai/triposr_cpu.py',
            self.assets / 'TripoSR/tsr/system.py',
            self.assets / 'weights/model.ckpt',
            self.assets / 'weights/config.yaml',
            self.assets / 'weights/dino-config.json',
        )
        for path in required:
            if not path.is_file():
                raise ValueError(f'TripoSR dependency missing: {path}')

    def generate(self, input_path: Path, output_dir: Path, config_path: Path | None = None) -> dict:
        if config_path is not None:
            raise ValueError('the TripoSR runner uses its pinned configuration')
        with TemporaryDirectory(prefix='.triposr-', dir=output_dir) as temp:
            output = Path(temp).resolve() / 'output'
            command = [
                str(self.python), '-E', '-m', 'ai.triposr_cpu',
                '--source', str(self.assets / 'TripoSR'),
                '--weights', str(self.assets / 'weights'),
                '--dino-config', str(self.assets / 'weights/dino-config.json'),
                '--input', str(input_path.resolve(strict=True)), '--output', str(output),
            ]
            try:
                subprocess.run(command, cwd=self.runtime, timeout=self.timeout, check=True,
                               stdout=subprocess.DEVNULL)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError('TripoSR inference timed out') from exc
            except subprocess.CalledProcessError as exc:
                raise RuntimeError(f'TripoSR process exited with code {exc.returncode}') from exc
            metadata = output / 'result.json'
            with metadata.open(encoding='utf-8') as stream:
                result = json.load(stream)
            if (result.get('schema_version'), result.get('provider'), result.get('status'),
                    result.get('model_path')) != ('0.1', self.name, 'succeeded', 'model.glb'):
                raise ValueError('TripoSR returned unexpected result metadata')
            (output / 'model.glb').replace(output_dir / 'model.glb')
            metadata.replace(output_dir / 'result.json')
            return result

    def prepare_preprocessed_input(self, source: Path, destination: Path):
        subprocess.run([
            str(self.python), '-E', '-c',
            'from ai.data_prepare import normalize_image; from pathlib import Path; '
            'import sys; normalize_image(Path(sys.argv[1]), Path(sys.argv[2]), 512)',
            str(source.resolve(strict=True)), str(destination.resolve()),
        ], cwd=self.runtime, timeout=30, check=True)

    def prepare_segmented_input(self, source: Path, destination: Path):
        outline = source.parent / 'plate-outline.json'
        subprocess.run([
            str(self.python), '-E', '-c',
            'from pathlib import Path; import sys; from ai.food_segmentation_pilot import prepare_upload; '
            'prepare_upload(*map(Path, sys.argv[1:]))', str(source.resolve(strict=True)),
            str(destination.resolve()), os.environ['MENUAR_U2NETP_WEIGHTS'], str(self.runtime),
            *([str(outline.resolve())] if outline.is_file() else []),
        ], cwd=Path(__file__).resolve().parents[2], timeout=90, check=True)
