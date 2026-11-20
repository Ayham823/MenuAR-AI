# Observed development environment

Baseline observed on 20 November 2026 in Asia/Jerusalem. The Ubuntu WSL2 checkout was `/home/win11/MenuAR-AI` on clean `main`, tracking `origin/main` at `43e57e2` (`chore: initialize MenuAR AI project`). The baseline tracked README, gitignore, a CPU smoke test and their code companions.

| Item | Observed value |
|---|---|
| Python in .venv | 3.12.3 |
| pip | 26.3 |
| PyTorch | 2.15.0+cpu |
| torch.cuda.is_available() | False |
| torch.version.cuda | None |
| pytest | 9.2.0 |
| Node in Ubuntu | v18.19.1 |
| npm in Ubuntu | 9.2.0 |
| Git on Windows | 2.50.0.windows.1 |
| GPU reported by Windows CIM | Intel Iris Xe Graphics |
| CPU | Intel Core i7-1255U |
| RAM visible to WSL | approximately 7.6 GiB and swap approximately 2 GiB |
| Free space on Windows C: | 83,564,335,104 bytes, approximately 77.8 GiB |
| Reported WSL virtual disk | approximately 887 GiB free; separate from host disk capacity |
| Docker CLI on Windows | 29.6.1 |
| Docker daemon | Docker Desktop engine was unreachable at observation |

WSL exposed `/dev/dxg`. Neither `nvidia-smi` nor the Windows GPU inventory demonstrated an NVIDIA GPU. No paid compute was started. Select a Node version for the chosen Next.js version when building that frontend. The baseline scalar autograd smoke returned one passing test, gradient 6.0 and weight approximately 2.4 after updating it. It provided no actual reconstruction or checkpoint-resume evidence at that point. See `python-freeze-2026-11-20.txt` and `FOUNDATION_VALIDATION_2026-11-20.md` for the historical record.
