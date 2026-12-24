# PackIt 1.0.2

PackIt is a desktop maker for compressed Windows game installers. Keep your
project files and test each installer before you share it.

This release adds an About button at the bottom of the navigation rail. The
About dialog shows the app version, bundled tools and license, and checks GitHub
for a newer release. The dialog and update status follow Material Design 3.
This release also includes the zipper icon and README updates from 1.0.1.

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
  PackIt converts non-MP3 music to MP3, with loop, autostart and volume
  settings.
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
