# Third-party software and AI models

Nyvorra's own code is under the [MIT licence](LICENSE). Nyvorra **does not include** the AI models or the AI engine.
The installer and the app download them from their official sources the first time they're needed, and each
one is covered by **its own licence**, which you accept by using it. Check each licence yourself, especially
before using anything you make for business. This list is for information and isn't legal advice.

## AI engine and tools (downloaded by the installer)
| Part | Where it comes from | Licence |
|---|---|---|
| Ollama (runs the chat models) | github.com/ollama/ollama | MIT |
| uv (installs a private Python) | github.com/astral-sh/uv | MIT / Apache-2.0 |
| Python 3.12 | python.org builds via uv | PSF License |
| PyTorch, diffusers, transformers, accelerate | pypi.org / pytorch.org | BSD-style / Apache-2.0 |
| FastAPI, Uvicorn, httpx, Pillow, NumPy, segno, psutil, imageio-ffmpeg | pypi.org | MIT / BSD / HPND / Apache-2.0 |
| Luau compiler (checks Roblox scripts) | github.com/luau-lang/luau | MIT |
| OpenSCAD (3D models, downloaded when first used) | openscad.org | GPL-2.0 |
| three.js r170 (3D viewer, included in `app/viewer3d.py`) | threejs.org | MIT |

## Chat models (downloaded through Ollama when you pick them)
Nyvorra shows these under made-up names (in brackets). The real model is named in the app next to each one.
| Models | Made by | Licence |
|---|---|---|
| Gemma 3 / Gemma 4 | Google | Gemma Terms of Use |
| Qwen 2.5 Coder, Qwen 3.5 | Alibaba Qwen | Apache-2.0 (check each size's model card) |
| DeepSeek R1, DeepSeek Coder, DeepSeek Coder V2 | DeepSeek | MIT / DeepSeek Model License (see model card) |
| gpt-oss | OpenAI | Apache-2.0 |
| Granite 4.2 (Quillon) | IBM | Apache-2.0 (see model card) |
| Qwen 3.5 9B (Lorvyn) | Alibaba Qwen | Apache-2.0 |
| Qwen 3.6 27B (Sorvek), Qwen 3.8 27B (Thalyx) | Alibaba Qwen | see each model card |
| GLM 4.7 Flash (Vexmor) | Zhipu AI | see model card |
| Nemotron 3.5 Lightning 30B (Aurrix) | NVIDIA | NVIDIA Open Model License (see model card) |
| MiMo V2.6 9B (Dravik) | Xiaomi | MIT |
| LFM3 1.7B (Wisp) | Liquid AI | LFM Open License v1.0 (see model card) |
| Kimi K2 / K3 (Kimi, online) | Moonshot AI | Modified MIT (see each model card) |
| Online models (optional, your own free Ollama account) | various, run by Ollama | Ollama's terms and each model's licence |

## Picture, video and song models (downloaded from Hugging Face / GitHub)
| Model | Made by | Licence |
|---|---|---|
| DreamShaper 8, DreamShaper XL Turbo, LCM DreamShaper v7 | Lykon, SimianLuo | CreativeML OpenRAIL-M / OpenRAIL++ |
| epiCRealism (Epic Realism) | emilianJR | CreativeML OpenRAIL-M |
| Stable Diffusion 1.5, SDXL Turbo | Runway/Stability AI | CreativeML OpenRAIL-M / Stability AI licence |
| Safe-picture filter (stable-diffusion-safety-checker) | CompVis | see model card |
| AnimateDiff-Lightning (videos) | ByteDance | CreativeML OpenRAIL-M |
| ACE-Step 1.5 (songs) | ACE Studio / StepFun | MIT (code), see model card for weights |

The OpenRAIL licences include **use restrictions** (for example: no illegal content, no harming people, no
misinformation, no impersonation). By using Nyvorra you agree to follow them.

Nyvorra is an independent project. It is not made by, affiliated with or endorsed by Google, Alibaba, DeepSeek,
OpenAI, Ollama, Stability AI, ByteDance, Microsoft, Apple, Roblox or any other company named here. All names
belong to their owners.
