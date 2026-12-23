# PackIt 1.0.0 alpha

This is an alpha build of PackIt, a desktop maker for compressed Windows game
installers. It is for testing. Keep your project files and test each installer
before you share it.

## Download

- **Windows installer** (`*-windows-x64-setup.exe`): installs PackIt for the
  current user and adds a Start Menu shortcut and an optional desktop shortcut.
  This is the best choice for 64-bit Windows 10 and 11.
- **Windows portable exe** (`*-windows-x64.exe`): a single-file app that runs
  from any folder.
- **Linux AppImage** (`*-linux-x64.AppImage`): make it executable and run it. If
  FUSE is missing, run it with `--appimage-extract-and-run`.
- **macOS disk image** (`*-macos-*.dmg`): open it and drag PackIt to
  Applications. Pick the file that matches your Mac architecture (`arm64` for
  Apple Silicon).

All packages include Python, Tk, Pillow, PyAV and the bundled FreeArc files. The
Windows packages also include the Inno Setup 6.7.4 compiler. You do not need to
install Python, FreeArc, Inno Setup or FFmpeg.

## What it does

- Five steps: Game, Compression, Artwork, Shortcuts and Build.
- Solid compression with the bundled FreeArc 0.666 (`-m3`, `-m5` or `-m7`).
- Installer build with the bundled Inno Setup 6.7.4 compiler. You can pick a
  newer copy on the Build step.
- Installer icon, wizard side art, small header logo, brand color and license
  page.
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

## Known limits in this alpha

- The finished game installer is not code signed. Windows SmartScreen may warn
  players until you sign it with your own certificate.
- At high display scaling, some fixed-size parts of the window, such as the
  navigation rail and the preview mockup, may clip. Text fields scale from font
  metrics.
- The Linux AppImage and macOS app are not signed. The macOS app may need a
  right-click and **Open** the first time. The Linux and macOS builds open the
  PackIt window, but building a game installer still needs Windows. These
  packages do not include the Inno Setup compiler.
- This alpha has not been tested on a physical Windows, Linux or macOS desktop.
  The workflow builds each package on a GitHub-hosted runner, and the automated
  test suite runs on Linux only.

## Checksums and source

The source for this release is the tagged commit. Build logs and the workflow
details are on the Actions page. To report a problem, open an Issue with your
Windows version, display scaling and the build log text.
