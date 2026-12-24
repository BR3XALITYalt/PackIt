# <img src="docs/icon.svg" alt="PackIt! icon" width="40" height="40" align="top"> PackIt!

PackIt! is a Python desktop app that repacks games and builds a Windows game
installer. It compresses your game files with the bundled copy of FreeArc, then
compiles the installer with Inno Setup. You can add an installer icon, side art,
a custom Welcome page heading and message, a header logo, a brand color,
background music, a license page and shortcuts.

PackIt! only reads your game folder. It writes build files to one temporary
folder and removes that folder after every build, including failed and cancelled
builds.

The app files, build commands and release downloads use the name PackIt without
the exclamation mark.

## Purpose and disclaimer

PackIt! repacks game files for legitimate personal use. Use it with game files
you own, or with files you have permission to distribute. Do not use it to
package, share or sell software or games you do not have the right to
distribute.

I am not liable for how you or anyone else uses this program. You are
responsible for what you pack, share and distribute.

![PackIt! Game step](docs/screenshots/step1.png)

## What you need

- Windows 10 or 11. PackIt! builds Windows game installers, and the Windows app
  includes the FreeArc helper and the Inno Setup compiler.
- Python 3.10 or newer with Tkinter (the standard python.org Windows installer
  includes it).
- Inno Setup 6.2 or newer. The Windows app includes Inno Setup 6.7.4, so you
  do not need a separate install. Use **Locate ISCC.exe...** on the Build step
  to pick a newer copy.
- FreeArc is already included in `vendor/freearc/`, with `srep64.exe` for the
  Insane compression level.
- Audio conversion uses PyAV, which includes FFmpeg and an MP3 encoder. It is
  installed from `requirements.txt` and included in the app builds, so you do
  not need a separate FFmpeg install.

## Run PackIt!

```bash
pip install -r requirements.txt
python -m packit
```

On Windows you can also double-click `app.pyw`. Keep `vendor/` next to the app.

## Builds and releases

The GitHub Actions workflow in `.github/workflows/windows-exe.yml` runs the tests
on Linux, then builds the Windows app with PyInstaller:

- Windows: a portable `PackIt.exe` and an Inno Setup installer that adds Start
  Menu and optional desktop shortcuts.

The Windows packages include Python, Tk, Pillow, PyAV, the bundled FreeArc files
and the Inno Setup compiler. The workflow runs on every push and pull request.
You can also start it from the Actions tab.

To publish a release, push a tag such as `v1.0.0`. The release job uploads the
Windows setup exe and the Windows portable exe to a normal GitHub release and
uses [docs/release-notes.md](docs/release-notes.md) as the release notes.
A tag with `-alpha` in it, such as `v1.0.0-alpha.6`, publishes a prerelease with
[docs/release-notes-alpha.md](docs/release-notes-alpha.md) instead.

To build the same exe on a Windows PC:

```powershell
pip install -r requirements.txt pyinstaller
python scripts/make_icon.py build/PackIt.ico
if (-not (Test-Path "samples/160.mp3")) { python scripts/make_samples.py }
New-Item -ItemType Directory -Force build/samples | Out-Null
Copy-Item "samples/*.mp3" "build/samples"
pyinstaller --noconfirm --clean --onefile --windowed --name PackIt `
  --icon build/PackIt.ico --hidden-import PIL._tkinter_finder `
  --add-data "vendor/freearc;vendor/freearc" `
  --add-data "vendor/inno;vendor/inno" `
  --add-data "build/samples;samples" app.pyw
```

The Windows exe includes the Inno Setup compiler from `vendor/inno/`. PackIt!
uses that copy first. To use a newer Inno Setup, install it and pick its
`ISCC.exe` with **Locate ISCC.exe...** on the Build step.

## The five steps

The wizard uses a light Material Design 3 theme with a navigation rail, filled
text fields and list rows. You can use every control from the keyboard, and the
focused control shows a focus ring. Text field height, padding and helper
placement scale with the font, so fields keep their layout at higher display
scaling.

1. On the Game step, choose the game folder and the `.exe` inside it. Add the
   title, version, publisher, install folder name and where to save the
   installer.
2. On the Compression step, pick Fast (`-m3`), Balanced (`-m5`), Maximum
   (`-m7`) or Insane (`-msrep64+lzma:512m:max`). Each level makes one solid
   archive. Insane adds srep64 before tuned LZMA with a 512 MB dictionary for a
   smaller archive. The step shows a RAM and time warning when you pick it: it
   can need 6 to 8 GB of RAM, extra temporary disk space and several times
   longer than Maximum. The installer needs about 1 GB of RAM while it unpacks
   the game. You can also verify the archive with FreeArc before you compile.
3. On the Artwork step, add an installer icon, tall wizard side art, a small
   header logo, brand color and a `.txt` or `.rtf` license file. For the icon
   and the logo, click **Use game .exe** to take the highest quality icon from
   the game executable. You can set the
   Welcome heading and Welcome message. Leave them empty for the default text.
   You can also add music in MP3, WAV, OGG, FLAC, M4A, WMA, Opus or AIFF format.
   PackIt! converts it to MP3 and lets you set loop, autostart and volume.
   Pick an MP3 bitrate (160 kbps is the default), then press **Play sample** to
   hear that quality. The preview shows the Welcome page.
4. On the Shortcuts step, choose the Start Menu shortcut, desktop shortcut and
   launch after install options. Players see a license page only when you add a
   license file.
5. On the Build step, review the summary and click **Build installer**. PackIt!
   shows the stage, percentage, and the FreeArc and Inno Setup logs. Use **Save
   log...** to save the build log for a bug report. You can cancel at any time.
   When the build finishes, click **Open output folder**.

Save and open your settings as a small `.packit.json` project file from the top
bar (or with `Ctrl+S` and `Ctrl+O`).

The **About** button at the bottom of the rail shows the app version, bundled
tools and license. It also checks GitHub for a newer release.

![PackIt! Artwork step](docs/screenshots/step3.png)

## What the finished installer does

- Installs the game into `Program Files\<Install folder name>` by default.
  Players can choose another folder.
- Shows a FreeArc extraction progress page with a Cancel button. The installer
  removes partly extracted files when extraction is cancelled or fails.
- Plays the selected music on the Welcome page. The "Play music during setup"
  checkbox controls it. Playback uses the Windows MCI player (`mciSendStringW`).
  If the music cannot play, the install continues.
- Creates the shortcuts you selected and offers to run the game at the end.
- Uninstalling removes only the game files from the archive. Extra files and
  folders in the install folder are kept.
- Silent installs (`/VERYSILENT`) skip music and the final launch option.

The installer is not code-signed. Windows SmartScreen may warn players until you
sign it with your own certificate.

![PackIt! Build step](docs/screenshots/build.png)

## How it is built

```
packit/
  models.py      project settings, validation, names, JSON save/load
  discovery.py   finds the bundled FreeArc, bundled Inno Setup or a newer ISCC.exe
  freearc.py     FreeArc command lines and console progress parsing
  audio.py       MP3 conversion, CBR level map and sample paths
  playback.py    Windows MCI sample playback
  images.py      built-in artwork, image fitting, icon/BMP/music placement
  iss.py         generates the Inno Setup script (including extraction code)
  builder.py     compress -> verify -> prepare art -> compile -> clean up
  theme.py       Material Design 3 color, type, shape and spacing tokens
  icons.py       outline navigation icons drawn with Pillow
  widgets.py     custom M3 Tk controls (buttons, fields, checks, switches)
  gui.py         the Tkinter wizard
vendor/freearc/  FreeArc 0.666 console tool, config, unarc.dll, srep64.exe and notices
vendor/inno/     Inno Setup 6.7.4 compiler files and license
samples/         Quality samples named by CBR bitrate, plus the source FLAC
scripts/         Helper scripts, including MP3 sample generation
tests/           tests for the core pieces, theme contrast and the GUI flow
app.pyw          double-click launcher
```

PackIt! stores the payload as one solid FreeArc archive. The setup program uses
FreeArc's `unarc.dll` with Inno Setup's `CreateCallback` support, so players do
not need FreeArc installed. PackIt! saves wizard images as 24-bit BMP so Inno
Setup 6.x can read them.

PackIt! converts added music to stereo MP3 at 44.1 kHz with PyAV, including
MP3 files, so the selected bitrate always applies. You can pick a CBR bitrate
from 320 kbps down to 64 kbps. The default is 160 kbps. Constant bit rate avoids
seek and duration problems that some Windows MCI devices have with VBR files.
The installer plays that MP3 through Windows MCI, so players do not need extra
audio codecs.

The quality samples are in `samples/`, named by bitrate such as `samples/160.mp3`.
They come from `samples/Dreams (Crushed Mix).flac`. The `MP3 quality samples`
GitHub Action runs when the source or sample script changes, and converts the
FLAC to CBR MP3 files only when needed.

FreeArc is distributed under GPLv2; see `vendor/freearc/LICENSE.txt` and
`vendor/freearc/GPL-2.0.txt`. srep64.exe is SREP 3.93a by Bulat Ziganshin; see
`vendor/freearc/SREP-NOTICE.txt` for the source package and license notes.
Inno Setup is included in the Windows packages under its own license; see
`vendor/inno/license.txt`. PackIt! itself is GPLv3 (see `LICENSE`).

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

GUI tests need Tkinter and a display, and they skip when either is missing. The
theme tests check the text and control color pairs against WCAG AA contrast. The
build tests use small fake FreeArc and ISCC programs, so they run on Linux
without Wine or Inno Setup.
