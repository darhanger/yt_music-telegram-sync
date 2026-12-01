<p align="right">English | <a href="README_RU.md">Русский</a></p>

<p align="center">
  <img src="docs/assets/banner.svg" width="100%" alt="YT Music Telegram Sync — Last.fm now playing bridge">
</p>

<h1 align="center">YT Music → Last.fm / Libre.fm → Telegram</h1>

<p align="center">
  A local Windows application that displays your current music<br>
  in <strong>Music on Profile</strong> or a temporary Telegram personal channel.
</p>

<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="Windows 10/11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?logo=windows11&logoColor=white">
  <img alt="Last.fm API" src="https://img.shields.io/badge/Last.fm-API-D51007?logo=lastdotfm&logoColor=white">
  <img alt="Telegram MTProto" src="https://img.shields.io/badge/Telegram-MTProto-26A5E4?logo=telegram&logoColor=white">
  <img alt="Unlicense" src="https://img.shields.io/badge/license-Unlicense-green">
</p>

The application reads the current track from Last.fm or Libre.fm, creates a Telegram audio file with metadata, and adds it to your profile music or posts it temporarily in your personal channel. Playback can come from YouTube Music or another player that sends now playing updates to either service.

> [!IMPORTANT]
> **Last.fm Pro is required to read tracks through the Last.fm API from December 1, 2026.** The owner of the API key needs an active Pro subscription for the read methods this app uses, including `user.getRecentTracks`. Existing keys can still send scrobbles for free. [Last.fm announcement](https://support.last.fm/t/api-update-pro-will-not-be-required-to-use-scrobbling-methods/121188)
>
> **Libre.fm is the free alternative in v1.2.4.** Connect Libre.fm in your scrobbler and enter your Libre.fm username in the app. If Last.fm returns HTTP 403, the app automatically switches to Libre.fm until restart. Leave both Last.fm fields blank to use Libre.fm alone.

> [!IMPORTANT]
> This is not a Telegram Bot API bot. Bot API cannot modify a user's profile music, so the application signs in locally as your Telegram client through Telethon. Never share your `telegram.session` file.

## How it works

```mermaid
flowchart LR
    YT[YouTube Music] --> S[Web Scrobbler<br>or Pano Scrobbler]
    S --> LF[Last.fm / Libre.fm<br>nowplaying]
    LF --> APP[YT Music<br>Telegram Sync]
    APP --> SM[Saved Messages]
    SM --> TG[Telegram<br>Music on Profile]
    APP --> CH[Public channel<br>track history]
```

The application:

- reads only active `nowplaying`, not the most recent completed scrobble;
- filters short `nowplaying` outages through multiple confirmation checks;
- runs in the system tray without a taskbar window;
- publishes either a placeholder or a real MP3 with title, artist, and artwork;
- maintains a bounded LRU cache and restores it after a restart;
- removes tracks added during the listening session after playback stops;
- can set a Telegram Premium emoji status while `nowplaying` is active and restore the previous one;
- can temporarily assign a selected public channel to the profile, keep a bounded track history there, and restore the previous personal channel;
- provides Russian and English localization for the setup window and system tray;
- lets you disable tray notifications or keep them visible without sound;
- supports pause, manual synchronization, and cleanup from the tray menu;
- never stores your Last.fm password, Telegram login code, or Telegram 2FA password.

## Quick start

### Requirements

- Windows 10 or 11;
- Python 3.11 or newer; Python 3.12 x64 is recommended;
- a Telegram account and a track source. Use Last.fm with a [Pro API key](https://www.last.fm/api/account/create) or [Libre.fm](https://libre.fm/) with your username;
- Telegram `api_id` and `api_hash` from [my.telegram.org/apps](https://my.telegram.org/apps);
- a scrobbler that supports your chosen track source;
- FFmpeg only for the `mixed` and `audio` modes.
- Telegram Premium only for automatic emoji status changes.
- an owned or administered public broadcast channel for channel mode; Telegram API does not accept groups or supergroups.

### Installation

Download the repository, open PowerShell in its directory, and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\setup.ps1
```

The script locates a compatible installed Python, creates `.venv`, installs the application, and opens the setup wizard. If Python is missing and `winget` is available, it offers to install Python 3.12. Then:

1. Select **Русский** or **English** in the upper-right corner.
2. In **Last.fm / Libre.fm**, enter your Last.fm username and API key. Enter your **Libre.fm username** to enable fallback. Leave both Last.fm fields blank to use Libre.fm alone.
3. Select **Test connection**. The result shows which service responded.
4. Enter your Telegram API ID, API hash, and phone number in international format.
5. Select **Send code**, then enter the Telegram login code.
6. If 2FA is enabled, enter its password — it is used only for this sign-in.
7. Select the music destination: **Profile**, **Personal channel**, or **Profile + channel**.
8. Optionally select an emoji status—it works in either mode. For channel mode, also click **Select…** next to the channel and follow the Telegram prompt.
9. Review the remaining options, select an audio mode and notification preferences, then click **Save**.

During initial installation, the window closes after saving; then open `start_tray.vbs`. When settings are opened from the tray, saving automatically restarts the application with the new configuration. Closing with the window's X button also saves valid changes; **Cancel** closes without saving.

> [!NOTE]
> The API requires your Last.fm username, not your email address. The username is part of your profile URL: `last.fm/user/USERNAME`.

## Sending YouTube Music to Last.fm and Libre.fm

In a browser, install [Web Scrobbler](https://webscrobbler.com/) and allow it to run on `music.youtube.com`. Open **Accounts** in the extension settings and connect your chosen service. Connect both accounts to use automatic fallback.

If Last.fm returns HTTP 403, the app polls Libre.fm until restart. At the next launch, it tries Last.fm first when its credentials are configured. Reading tracks from Libre.fm only requires your username. For a new Libre.fm account, the API exposes the current track after the first completed scrobble.

On Android, you can use the official Last.fm app or Pano Scrobbler. External scrobbling from the native YouTube Music app is limited on iOS; a practical alternative is YouTube Music in Safari with a compatible scrobbler.

Before starting synchronization, make sure your chosen service shows the current track.

## Audio modes

| Mode | Behavior | FFmpeg | Best for |
|---|---|:---:|---|
| `placeholder` | Immediately publishes a short silent MP3 with metadata and artwork | No | The fastest and most reliable mode |
| `mixed` | Publishes cached audio immediately. For a new track, publishes a placeholder and replaces it in the background | Yes | The best balance between speed and real audio |
| `audio` | Publishes cached audio or waits for the download to finish | Yes | When a placeholder must never be shown |

Install FFmpeg for `mixed` and `audio`:

```powershell
winget install --id Gyan.FFmpeg -e
ffmpeg -version
```

Audio is located through `yt-dlp` using the artist and title. Last.fm does not provide the original YouTube `videoId`, so the result may occasionally be another version, a remix, or a live recording. The application falls back to a placeholder when audio cannot be found.

In `mixed` and `audio` modes, finished MP3s are stored for 30 days after download in the `audio-cache` folder in the app’s data directory. Replaying a track during that period can skip searching, downloading, and encoding. `yt-dlp` selects the best available audio stream, and FFmpeg uses 320 kbps when converting to MP3. The application uses Deno or Node.js for YouTube formats that require JavaScript when a supported runtime is on `PATH`.

> [!WARNING]
> Downloading and republishing audio may be governed by the service terms and copyright law in your jurisdiction. You are responsible for how you use the `mixed` and `audio` modes.

## Running the application

### System tray

Open `start_tray.vbs`. The application starts through `pythonw.exe`, without a console or taskbar button. Its icon may be hidden behind the `^` arrow in the notification area.

The tray menu lets you:

- pause or resume synchronization;
- check the current track immediately;
- remove profile music created by the application;
- remove the application's channel posts;
- edit settings;
- open the log or application data directory;
- restart or exit the application.

### Diagnostic console

```text
start_console.bat
```

Press `Ctrl+C` to stop it.

### Start with Windows

1. Press `Win+R`.
2. Enter `shell:startup`.
3. Create a shortcut to `start_tray.vbs` in the opened directory.

## Synchronization settings

| Option | Purpose |
|---|---|
| Language | Switches the setup window immediately; after saving, the tray menu and notifications use the same language |
| Polling interval | Time between requests to the active service. The minimum is 3 seconds, and 5–10 seconds is recommended |
| Checks before idle | Number of empty responses required to confirm playback has stopped; 3 is recommended |
| Tracks in history | Maximum LRU history size for the selected destination(s) |
| Parallel downloads | Number of background download workers used by `mixed` mode |
| Interface theme | Switches between the modern dark theme and the light theme; dark is the default |
| Music destination | `Profile` saves the history to Music on Profile; `Personal channel` publishes it to the channel; `Profile + channel` does both without downloading twice |
| Now playing channel | ID of a public broadcast channel; **Select…** reads it from the Telegram profile settings |
| Emoji status while nowplaying | The checkbox enables automatic status changes; the selected custom emoji ID is retained while disabled |
| Remove music when idle | Removes all tracked session entries from the profile after a confirmed stop |
| Show system notifications | Enables track, error, cleanup, and settings notifications from the tray application |
| Play notification sound | Keeps notifications visible but sends them to Windows with the `NIIF_NOSOUND` flag when disabled |

Cleanup happens after `nowplaying` disappears and the configured number of empty checks has completed.

The **Emoji status while nowplaying** checkbox explicitly enables or disables the feature without deleting the selected ID. The **Select…** button verifies Telegram Premium, remembers the current status, and asks you to set the desired ordinary emoji status in Telegram. After reading its ID, the wizard immediately restores the original status. During synchronization, the selected emoji is set for active `nowplaying` and the previous status is restored after confirmed idle, pause, or a normal application exit. If you manually change the status while listening, that change is preserved.

In **Personal channel** mode, the wizard similarly asks you to temporarily choose a channel through **Telegram → Edit Profile → Personal Channel**, reads its ID, and restores the original channel. During `nowplaying`, the application assigns the selected channel to the profile and keeps up to **Tracks in history** audio posts there (20 by default). When the limit is reached, the least recently played track is removed; replaying a retained track moves its post to the end without downloading it again. On confirmed idle, pause, or normal exit, all of these posts are deleted and the previous personal channel is restored. Music is not added to Music on Profile and Saved Messages is not used. Emoji status can be enabled independently in this mode too. Manual personal-channel and emoji-status changes made while listening are preserved.

In **Profile + channel** mode, the application uploads the file to Saved Messages and reuses the returned Telegram document for Music on Profile and the channel. The same bounded LRU history is retained in both places. On idle, all channel posts are deleted. Profile music is removed only when **Remove profile music when now playing disappears** is enabled.

## Data and security

New installations from the source ZIP store their data in `data\` alongside the app. Existing Windows profiles in `%APPDATA%\YTMusicTelegramSync\` continue to use that directory unless a profile is already configured in `data\`. Wheel installations use the user data directory.

When installed from the project folder, user data lives in `data` next to `start_tray.vbs`. Close the application and move the entire `data` folder when relocating it.

```text
data\
├── config.json          # settings and API credentials
├── config.draft.json    # unfinished initial-setup draft
├── state.json           # created messages and pending Telegram profile restoration
├── telegram.session     # authorized Telegram session
├── logs\app.log         # rotating application log
├── audio-cache\         # 30-day MP3 cache
├── yt-dlp-cache\        # YouTube extractor cache
└── tmp\                 # temporary download and upload files
```

The Last.fm password is not required. Telegram login codes and 2FA passwords are never written to disk. The log filter redacts the Last.fm API key from HTTP errors.

API keys, hashes, and the phone number are masked by default in the setup window and can be revealed with **Show credentials**. Never publish:

- `telegram.session` or `*.session-journal`;
- `config.json` or `config.draft.json`;
- screenshots with revealed credentials;
- API keys, API hashes, phone numbers, or log fragments containing personal data.

These files are already excluded through `.gitignore`.

## Troubleshooting

<details>
<summary><strong>The track appears in history, but Telegram does not update</strong></summary>

Make sure the track has an active `nowplaying` status. Check that your scrobbler is connected to the service shown in the test result and has permission to run on `music.youtube.com`.
</details>

<details>
<summary><strong>Music remains in Telegram after pausing playback</strong></summary>

The application waits for `nowplaying` to disappear and for several empty responses. With default settings, cleanup takes about 15 seconds plus any delay introduced by the scrobbler itself.
</details>

<details>
<summary><strong>Mixed mode does not replace the placeholder</strong></summary>

Check `ffmpeg -version`, YouTube connectivity, and the app log via **Open log** in the tray. If audio cannot be located, the placeholder intentionally remains in the profile.
</details>

<details>
<summary><strong>The Telegram session is no longer authorized</strong></summary>

Open **Settings** from the tray menu, request a new Telegram code, and sign in again. Saving the settings restarts the application automatically.
</details>

<details>
<summary><strong>The tray icon is missing</strong></summary>

Check the hidden icons behind the `^` arrow. If the process has exited, run `start_console.bat` and inspect the reported error.
</details>

<details>
<summary><strong>Setup reports that no suitable Python runtime was found</strong></summary>

Allow `setup.ps1` to install Python when prompted, or install it manually and rerun the script:

```powershell
winget install --id Python.Python.3.12 -e
```

If Python was installed manually, open a new PowerShell window before running `setup.ps1` again.
</details>

<details>
<summary><strong>The listening emoji remains after the application crashed</strong></summary>

The previous emoji status is saved in `state.json`. After a forced process termination, the application restores it on the next launch if the current status is still the listening emoji set by the application. A manual status change made in another Telegram client is never overwritten.
</details>

<details>
<summary><strong>The music personal channel remains after a crash</strong></summary>

Like the emoji status, the previous personal channel is saved in `state.json`. After a forced termination, the application restores it on the next launch only if the personal channel is still the one set by the application. Manual changes are preserved, and remaining audio posts are removed after the next confirmed idle in the same channel mode.
</details>

## Development

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy src
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The application version has a single source in `yt_music_telegram_sync.__version__` and is also shown by `--version`, in the setup window, and in the tray tooltip. To prepare and publish a release from a clean working tree:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\release.ps1 -Version 1.2.4 -Push
```

Every push to `main` runs CI without publishing a GitHub Release. Use the command above to publish a release: the script creates a release commit when needed, creates the stable `v1.2.4` tag, and pushes both. Pushing that tag starts the release workflow, verifies the version, and publishes a regular GitHub Release with a wheel and source ZIP. See [CONTRIBUTING.md](CONTRIBUTING.md) or [CONTRIBUTING_RU.md](CONTRIBUTING_RU.md).

Project structure:

```text
src/yt_music_telegram_sync/  application and CLI
  assets/setup_wizard.ui   Qt Designer setup form
  assets/*.qss             dark and light form themes
tests/                       unit and regression tests
.github/workflows/           Windows CI for Python 3.11–3.14
setup.ps1                    installation and initial setup
release.ps1                  version, validation, tagging, and optional push
start_tray.vbs               silent system-tray launcher
start_console.bat            diagnostic launcher
```

The setup window uses PySide6. Open `src/yt_music_telegram_sync/assets/setup_wizard.ui`
in Qt Designer to edit its layout. Event handlers live in `setup_wizard.py` and
network operations in `setup_backend.py`.

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines.

## Origin and license

This project was inspired by [therepanic/spotify-telegram-sync](https://github.com/therepanic/spotify-telegram-sync), and reads `nowplaying` from Last.fm or Libre.fm. It focuses on a local Windows GUI/system-tray workflow.

The code is released into the public domain under the [Unlicense](LICENSE). This project is not affiliated with YouTube, Last.fm, Telegram, or any content rights holder.
