# Nyvorra v1.2

**Your own AI, on your own computer.** Nyvorra chats, writes code, makes pictures, videos, songs, games and 3D models, and plays chess with talking coaches, using free open AI models that run on your PC or Mac.

[![Website](https://img.shields.io/badge/Website-Download-8b5cf6?style=for-the-badge)](https://h6frfm866w-web.github.io/Orbit-Local-Ai/)
[![Support me on Ko-fi](https://img.shields.io/badge/Support%20me%20on-Ko--fi-FF5E5B?logo=ko-fi&logoColor=white&style=for-the-badge)](https://ko-fi.com/voltbench)

> ## ⚠️ USE AT YOUR OWN RISK
> Nyvorra is free software provided **"AS IS", with NO WARRANTY**. AI answers and anything it makes can be **wrong or made up**: don't rely on them for medical, legal, money or safety decisions. It downloads 10 to 30 GB of AI models, each with **its own licence**, and works your computer hard. The authors are **not responsible** for any damage, data loss or other problems.
> The installer asks you to type **I AGREE**, and the app asks again before first use. Read the [DISCLAIMER](DISCLAIMER.md), [terms](https://h6frfm866w-web.github.io/Orbit-Local-Ai/terms.html) and [privacy notice](https://h6frfm866w-web.github.io/Orbit-Local-Ai/privacy.html).

## Download
Get it from the **[website](https://h6frfm866w-web.github.io/Orbit-Local-Ai/)**, or directly:
- Windows 10/11: [`docs/downloads/Nyvorra-Windows.zip`](docs/downloads/Nyvorra-Windows.zip)
- Mac (Apple chip, macOS 14+): [`docs/downloads/Nyvorra-Mac.zip`](docs/downloads/Nyvorra-Mac.zip)

### Windows
1. Unzip and move the **Nyvorra** folder somewhere with 30 GB free (for example `C:\Nyvorra`, not OneDrive).
2. Double-click **Install Nyvorra.bat** (SmartScreen: More info → Run anyway). Type **I AGREE**.
3. Open **Nyvorra** from the desktop and accept the terms.

### Mac
1. Unzip and move the folder where you want to keep it.
2. Double-click **Install Nyvorra.command** (blocked? System Settings → Privacy & Security → Open Anyway). Type **I AGREE**.
3. Open Nyvorra from Launchpad and accept the terms.


## Access levels
| Level | What it adds | How to get it |
|---|---|---|
| **Nyvorra** | Chat, code, songs, games, Roblox, 3D, apps, chess, phone | Download |
| **Beta** ![BETA](https://img.shields.io/badge/-BETA-a855f7) | Picture and video maker | Free: Settings → Join Beta |
| **Alpha** ![ALPHA](https://img.shields.io/badge/-ALPHA-000000) | Fix my PC (Windows) | Waitlist: [join here](https://github.com/h6frfm866w-web/Orbit-Local-Ai/issues/new?title=Alpha%20waitlist%3A%20) with your Computer ID |
| **Admin− / Admin** ![ADMIN](https://img.shields.io/badge/-ADMIN-22d3ee) | Alpha + Admin badge | By invitation |

Access codes start with `NYV-` and are signed by the owner. A code is either for one Computer ID or an email invite that works on the first computer it's entered on. Codes can have an end date and can be withdrawn: withdrawn code ids are published in a signed [`access.json`](access.json) that every Nyvorra checks.

> Nyvorra used to be called **Orbit**. A few file names (`Start Orbit.bat`, `Update Orbit.bat`) keep the old name so older copies can still update.

## Feedback
In Nyvorra: Settings → Feedback, or [open an issue](https://github.com/h6frfm866w-web/Orbit-Local-Ai/issues/new).

## Updates
Nyvorra checks [`latest.json`](latest.json) every few hours and installs new versions when nothing is running (Settings → Updates turns that off). **Every update is signed (Ed25519)**: Nyvorra refuses any file that doesn't match the project key, test-starts the new version first, and keeps a backup of the old files.

## Privacy
No accounts, no ads, no analytics. Your chats and creations stay in the Nyvorra folder. Web search, update checks, downloads and the optional online models (your own Ollama account) use the internet. Details: [privacy notice](https://h6frfm866w-web.github.io/Orbit-Local-Ai/privacy.html).

## What's here
| Path | What |
|---|---|
| `src/` | Nyvorra source: the app (`app/`), Windows and Mac installers |
| `docs/` | The website (GitHub Pages), including the downloads |
| `latest.json` | The update feed Nyvorra reads |
| `access.json` | Signed list of withdrawn access codes |
| `THIRD-PARTY.md` | Licences of the models and tools Nyvorra downloads |

## Support
Nyvorra is free. If it helped you, you can [buy me a coffee on Ko-fi](https://ko-fi.com/voltbench).

## Licence
Nyvorra's code is [MIT](LICENSE), with no warranty. AI models and tools have their own licences: see [THIRD-PARTY.md](THIRD-PARTY.md). Nyvorra is an independent project, not affiliated with Google, Alibaba, DeepSeek, OpenAI, Ollama, Stability AI, ByteDance, Microsoft, Apple, Roblox or Anthropic.
