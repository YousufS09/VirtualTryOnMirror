# Dev machine profile: interim benchmark machine

**Purpose**: Record the hardware used for all benchmarks until the in-store mirror hardware is finalised (task A-6). Human decision 2026-11-08: "Use my current development machine as the initial benchmark machine."

**Collected**: 2026-11-08, read-only queries via PowerShell (`Get-CimInstance Win32_Processor / Win32_ComputerSystem / Win32_PhysicalMemory / Win32_VideoController / WmiMonitorListedSupportedSourceModes`, `Get-PnpDevice -Class Camera,Image`, `nvidia-smi --query-gpu`, `powercfg /getactivescheme`). No serial numbers recorded.

| Item | Value | Source |
|---|---|---|
| Machine | HP Victus Gaming Laptop 15-fb0xxx | Win32_ComputerSystem |
| OS | Windows 11 Home Single Language 10.0.26300, 64-bit | Win32_OperatingSystem |
| CPU | AMD Ryzen 5 5600H, 6 cores / 12 threads, 3.3 GHz base, L2 3 MB, L3 16 MB | Win32_Processor |
| RAM | 8 GB DDR4-3200 (1 module; 7.3 GB visible to the OS) | Win32_PhysicalMemory |
| iGPU | AMD Radeon Graphics (integrated), driver 31.0.21914.8004 | Win32_VideoController |
| dGPU | NVIDIA GeForce RTX 3050 Laptop GPU, 4096 MiB, driver 592.82 | nvidia-smi |
| Display | Built-in panel, native 1920×1080 @ 60 Hz, ~34×19 cm; Windows scaling 125 % (desktop 1536×864 logical) | WMI monitor modes, AppliedDPI = 120 |
| Camera | HP Wide Vision HD Camera (built-in), status OK. **Supported resolutions/frame rates NOT TESTED**; must be read from `MediaStreamTrack.getSettings()` / OpenCV in Phase B | Get-PnpDevice |
| Power | Laptop with battery; power plan "Balanced" | Win32_Battery, powercfg |
| Toolchain | Python 3.11.4, Node 24.14.1, npm 11.11.0, git 2.49.0 | `--version` |

## Benchmarking implications
- **This machine has a discrete NVIDIA GPU; the mirror machine may not.** Every Phase B/D benchmark must report a **CPU-only** result (GPU disabled or not used by the code path) alongside any GPU result. CPU-only is the number that counts against `poc-targets.md`.
- **Hybrid graphics:** browsers may render on the iGPU or the dGPU. Record which adapter WebGL uses (`WEBGL_debug_renderer_info`) in each rendering benchmark.
- **Laptop variance:** record whether it's on mains power or battery and the power plan, and let thermals settle before timed runs. Plugged-in plus "Balanced" is the default benchmark condition unless an ADR says otherwise.
- **8 GB RAM is a tight budget** for running perception, reconstruction and a browser together. Measure peak memory.
- **Built-in laptop webcam ≠ mirror camera.** Field of view, resolution and position differ from a mounted mirror camera, so treat alignment and measurement results from it as indicative only.
