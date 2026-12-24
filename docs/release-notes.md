# PackIt 1.1.7

PackIt is a desktop maker for compressed Windows game installers. Keep your
project files and test each installer before you share it.

This hotfix lets the PackIt installer close a running PackIt app during an
update. The installer now asks for administrator rights, which Windows needs
to close the app. It still installs into the same per-user folder as before.

The 1.1.6 release fixed installer compilation in 1.1.5. The generated script
passed an extra empty argument to the FreeArc extraction call, so Inno Setup
reported an invalid number of parameters. The extra argument is removed and
the script compiles again.

The 1.1.5 release fixed installer compilation in 1.1.4. Inno Setup rejected
the `hidden` flag on the uninstall manifest entry. The manifest now uses the
`Attribs: hidden` setting, so the file is hidden on Windows and the script
compiles.

The 1.1.4 release fixed a bug in 1.1.3. FreeArc 0.666 rejected the srep64
section in `arc.ini` because it had a `header` line that FreeArc does not
support. That warning made every build fail, even Maximum, after the archive
was made. The line is removed from the app config and from the installer's
unarc.dll config, so builds complete again.

The 1.1.3 release lets the installer icon and the small header logo come from
the game executable. On the Artwork step, click **Use game .exe** for either
field. PackIt reads the largest and deepest icon in the .exe and fits it to
the icon or header logo. You can also pick an .exe with **Browse...**.

The 1.1.2 release added the Insane compression level. It runs srep64 before
tuned LZMA with a 512 MB dictionary to make a smaller solid archive, and it
shows a RAM and time warning: a build can need 6 to 8 GB of RAM, extra
temporary disk space and several times longer than Maximum, and the installer
needs about 1 GB of RAM while it unpacks the game. Other levels do not use
srep64 or change their output. The 1.1.2 release also added the uninstall
manifest, high display scaling fixes and the **Save log...** button.

The 1.1.1 release made the selected MP3 bitrate apply to MP3 files too.
The 1.1.0 release added the bitrate choice, sample playback, the installer
music button and the startup update notice.

## Download

- **Windows installer** (`*-windows-x64-setup.exe`): installs PackIt into your
  user folder and adds a Start Menu shortcut and an optional desktop shortcut.
  It asks for administrator rights so it can close a running PackIt app.
  This is the best choice for 64-bit Windows 10 and 11.
- **Windows portable exe** (`*-windows-x64.exe`): a single-file app that runs
  from any folder.

The Windows packages include Python, Tk, Pillow, PyAV, the bundled FreeArc files
and the Inno Setup 6.7.4 compiler. You do not need to install Python, FreeArc,
Inno Setup or FFmpeg.

## What it does

- Five steps: Game, Compression, Artwork, Shortcuts and Build.
- Solid compression with the bundled FreeArc 0.666 (`-m3`, `-m5`, `-m7` or
  Insane: srep64 plus `lzma:512m:max`).
- Installer build with the bundled Inno Setup 6.7.4 compiler. You can pick a
  newer copy on the Build step.
- Installer icon, wizard side art, custom Welcome page heading and message,
  small header logo, brand color and license page.
- The Welcome page shows the side artwork. You can use the PackIt default text
  or write your own heading and message.
- Step pages scroll when the window is small or display scaling is high, so no
  control is cut off by the footer.
- Optional music in MP3, WAV, OGG, FLAC, M4A, WMA, Opus or AIFF format.
  PackIt converts added music to stereo CBR MP3 with a bitrate choice from
  320 kbps to 64 kbps, including MP3 files. The default is 160 kbps. Loop,
  autostart and volume settings are included.
- Each music bitrate has a sample in `samples/` named by its bitrate, such as
  `samples/160.mp3`. The **Play sample** button plays the sample for the
  selected bitrate.
- The setup footer has a music button. Click the green speaker to mute music,
  and click the red crossed speaker to play music again.
- A startup update notice appears when a newer release is available.
- Start Menu shortcut, desktop shortcut, launch after install, extraction
  progress and cancel. The Build step has a **Save log...** button for bug
  reports.
- Uninstalling removes only the game files from the archive. Extra files and
  folders in the install folder are kept.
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
- PackIt has not been tested on a physical Windows desktop. The workflow
  builds the Windows package on a GitHub-hosted Windows runner, and the
  automated test suite runs on Linux only.

## Checksums and source

The source for this release is the tagged commit. Build logs and the workflow
details are on the Actions page. To report a problem, open an Issue with your
Windows version, display scaling and the build log text.
