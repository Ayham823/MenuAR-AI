# Device and environment profile specification

Record a pseudonymous device ID, responsible person and review date, OS edition/build and patch eligibility, CPU model and logical processors, usable RAM, GPU/VRAM and driver, relevant runtime/providers and whether they actually executed, native architecture, local total/free storage, code revision, lock SHA-256s, package and interpreter versions, resource limits, fallback, and verification outcome. Keep credentials, hardware serials and private paths out of shared profiles. Capture unknown observations explicitly.

| Profile | Qualification and fallback |
| --- | --- |
| x86-64 Windows/Linux CPU | Mandatory. Python 3.12, uv 0.13.0, torch 2.15.0+cpu, locked Node browser tests. Use independent local roots. Record actual lock identities and measured tests. |
| NVIDIA CUDA | Optional, separate environment. Require a supported driver/runtime and model/provider pins with later approval. Fall back to the CPU reference when valid and record the actual provider. |
| AMD-compatible inference | Candidate only. ONNX Runtime DirectML on supported Windows/DX12 can run compatible ONNX graphs. Vulkan through ncnn is another candidate. Both need separately approved dependencies, operator/format compatibility, measured output parity and resource limits. |
| Future GPU workstation | Qualify OS support, device and driver, host RAM, VRAM, scratch, rights, and approved isolation. Keep a separate environment and retain the CPU reference. |
| Approved cloud | Future separate approval for account, region, costs, custody and access. Treat runtime and provider like a separate device and retain attributable receipts. |
| Other environments | Mark as unqualified until reproducible lock support and gated tests exist. |

## Restored Windows profile

| Observation | Value |
| --- | --- |
| OS | Windows 10 Home 22H2, build 19045.6456, x64 |
| CPU and RAM | Intel Core i5-9400F, 6 logical processors, 17,120,546,816 bytes visible RAM |
| GPU and driver | Radeon RX 5500 XT, 8 GB VRAM class, driver 32.0.21030.2001 |
| Providers | CPU baseline verified. D3D12, DirectML and Vulkan loader files present. CUDA tools and NVIDIA device unavailable. No inference provider executed. |
| Storage | 478.9 GB usable C: volume, approximately 89.7 GB free at implementation intake. Check headroom before an approved restore. |
| Locks | uv.lock SHA-256 905ff9bd6f6b702dda87a0e74315291d6dd9928893bf802060fd799fe5db101a. frontend/package-lock.json SHA-256 5efb5273d597d5b056b705cda5982ab7cd5b4c2a2b1b045f5c1266dbc9b17634. |
| Patch eligibility | The installed build predates published October 2026 ESU builds. Standard Home 22H2 servicing ended in October 2025. Consumer ESU coverage ended October 13, 2026. Current enrollment and an eligible ongoing update path were not demonstrated. Keep this host to synthetic development evidence until patch eligibility is independently qualified. |
| Resource policy | CPU and bounded synthetic verification. The 8 GB GPU and observed DLLs do not establish model fit or training capability. |

[Microsoft Windows 10 release information](https://learn.microsoft.com/en-us/windows/release-health/release-information) · [Microsoft ESU information](https://www.microsoft.com/en-us/windows/extended-security-updates) · [ONNX Runtime DirectML](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html) · [ncnn Vulkan support](https://github.com/Tencent/ncnn/wiki/vulkan-notes)
