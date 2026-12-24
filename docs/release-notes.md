# PackIt 1.1.0

PackIt is a desktop maker for compressed Windows game installers. Keep your
project files and test each installer before you share it.

This release adds a bitrate choice for background music. Pick a CBR bitrate
from 320 kbps down to 64 kbps. The default is 160 kbps. Press **Play sample** to
hear the selected bitrate before you build. The installer footer now has a
music button with a green speaker when music plays and a red crossed speaker
when music is muted. PackIt also shows a small notice at startup when a newer
release is available.

## Download

- **Windows installer** (`*-windows-x64-setup.exe`): installs PackIt for the
  current user and adds a Start Menu shortcut and an optional desktop shortcut.
  This is the best choice for 64-bit Windows 10 and 11.
- **Windows portable exe** (`*-windows-x64.exe`): a single-file app that runs
  from any folder.

The Windows packages include Python, Tk, Pillow, PyAV, the bundled FreeArc files
and the Inno Setup 6.7.4 compiler. You do not need to install Python, FreeArc,
Inno Setup or FFmpeg.

## What it does

- Five steps: Game, Compression, Artwork, Shortcuts and Build.
- Solid compression with the bundled FreeArc 0.666 (`-m3`, `-m5` or `-m7`).
- Installer build with the bundled Inno Setup 6.7.4 compiler. You can pick a
  newer copy on the Build step.
- Installer icon, wizard side art, custom Welcome page heading and message,
  small header logo, brand color and license page.
- The Welcome page shows the side artwork. You can use the PackIt default text
  or write your own heading and message.
- Step pages scroll when the window is small or display scaling is high, so no
  control is cut off by the footer.
- Optional music in MP3, WAV, OGG, FLAC, M4A, WMA, Opus or AIFF format.
  PackIt converts non-MP3 music to stereo CBR MP3 with a bitrate choice from
  320 kbps to 64 kbps. The default is 160 kbps. Loop, autostart and volume
  settings are included.
- Each music bitrate has a sample in `samples/` named by its bitrate, such as
  `samples/160.mp3`. The **Play sample** button plays the sample for the
  selected bitrate.
- The setup footer has a music button. Click the green speaker to mute music,
  and click the red crossed speaker to play music again.
- A startup update notice appears when a newer release is available.
- Start Menu shortcut, desktop shortcut, launch after install, extraction
  progress and cancel.
- Save and open project files as `.packit.json`.
- The game folder is only read. Temporary build files are removed after every
  build, including failed and cancelled builds.

## Before you build an installer

The Windows packages include the Inno Setup 6.7.4 compiler, so you can build a
game installer without a separate Inno Setup install. To use a newer copy,
choose its `ISCC.exe` with the **Locate ISCC.exe...** button on the Build step.
FreeArc is already inside the app.

## Known limits

- The finished game installer is not code signed. Windows SmartScreen may warn
  players until you sign it with your own certificate.
- At high display scaling, some fixed-size parts of the window, such as the
  navigation rail and the preview mockup, may clip. Text fields scale from font
  metrics.
- PackIt has not been tested on a physical Windows desktop. The workflow
  builds the Windows package on a GitHub-hosted Windows runner, and the
  automated test suite runs on Linux only.

## Checksums and source

The source for this release is the tagged commit. Build logs and the workflow
details are on the Actions page. To report a problem, open an Issue with your
Windows version, display scaling and the build log text.
