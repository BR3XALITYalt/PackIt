# PackIt 1.0.0 alpha 1

This is the first alpha build of PackIt, a desktop maker for compressed Windows
game installers. It is for testing. Keep your project files and test each
installer before you share it.

## Download

The attached `PackIt-v1.0.0-alpha.1-windows-x64.exe` is a single-file Windows
app for 64-bit Windows 10 and 11. It includes Python, Tk, Pillow and the bundled
FreeArc files. You do not need to install Python or FreeArc.

## What it does

- Five steps: Game, Compression, Artwork, Shortcuts and Build.
- Solid compression with the bundled FreeArc 0.666 (`-m3`, `-m5` or `-m7`).
- Installer build with Inno Setup 6.2 or newer.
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

Install Inno Setup 6.2 or newer on the same PC. PackIt looks for `ISCC.exe` and
has a **Locate ISCC.exe...** button on the Build step. FreeArc is already inside
the app.

## Known limits in this alpha

- The finished game installer is not code signed. Windows SmartScreen may warn
  players until you sign it with your own certificate.
- At high display scaling, some fixed-size parts of the window, such as the
  navigation rail and the preview mockup, may clip. Text fields scale from font
  metrics.
- This alpha has not been tested on a physical Windows PC. The Windows build is
  produced by GitHub Actions on a hosted Windows runner, and the automated test
  suite runs on Linux.

## Checksums and source

The source for this release is the tagged commit. Build logs and the workflow
details are on the Actions page. To report a problem, open an Issue with your
Windows version, display scaling and the build log text.
