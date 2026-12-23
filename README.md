# PackIt

PackIt is a small Python GUI that makes a Windows game installer. It compresses
your game with the bundled copy of FreeArc, then compiles a wizard-style installer
with Inno Setup. Add a logo, side art, a brand color, MP3 or WAV music, a license
page and shortcuts.

We compress, no mess: PackIt only reads your game folder. All build files go to
one temporary folder that is removed after every build, including failed and
cancelled builds.

![PackIt Game step](docs/screenshots/step1.png)

## What you need

- Windows 10 or 11 for the finished installer. The PackIt GUI is plain Tkinter
  and also starts on Linux for development.
- Python 3.10 or newer with Tkinter (the standard python.org Windows installer
  includes it).
- Inno Setup 6.2 or newer. Tested with Inno Setup 6.2.2 and 6.7.4. PackIt looks
  for `ISCC.exe` in the usual places and has a **Locate ISCC.exe...** button on
  the Build step.
- FreeArc: already included in `vendor/freearc/`. No extra download is needed.

## Run PackIt

```bash
pip install -r requirements.txt
python -m packit
```

On Windows you can also double-click `app.pyw`. Keep `vendor/` next to the app.

## Windows executable

The GitHub Actions workflow at `.github/workflows/windows-exe.yml` runs the tests
on Linux, then builds a single-file `PackIt.exe` on Windows with PyInstaller.
The exe includes Python, Tk, Pillow and the bundled FreeArc files. The workflow
runs on every push and pull request, and you can start it by hand from the
Actions tab.

To publish an alpha prerelease, push a tag such as `v1.0.0-alpha.1`. The workflow
builds the exe and attaches `PackIt-v1.0.0-alpha.1-windows-x64.exe` to a GitHub
prerelease with [docs/release-notes-alpha.md](docs/release-notes-alpha.md).

To build the same exe on a Windows PC:

```powershell
pip install -r requirements.txt pyinstaller
python scripts/make_icon.py build/PackIt.ico
pyinstaller --noconfirm --clean --onefile --windowed --name PackIt `
  --icon build/PackIt.ico --add-data "vendor/freearc;vendor/freearc" app.pyw
```

Inno Setup is not bundled in the exe. Install Inno Setup 6.2 or newer on the
PC where you build installers.

## The five steps

The wizard uses a light Material Design 3 theme with semantic color and type
tokens, a compact navigation rail, filled text fields, list rows and tonal
surfaces. Every control works from the keyboard and shows a focus ring. Text
field height, padding and helper placement come from font metrics, so fields
keep their layout at higher display scaling.

1. **Game** - choose the game folder, the game `.exe` inside it, title, version,
   publisher, install folder name and where to save the installer.
2. **Compression** - pick Fast (`-m3`), Balanced (`-m5`) or Maximum (`-m7`).
   Every level makes one solid archive. You can also verify the archive with
   FreeArc before compiling.
3. **Artwork** - add an installer icon, tall wizard side art, a small header
   logo, brand color and a `.txt` or `.rtf` license file. Add optional MP3 or
   WAV music with loop, autostart and volume settings. The preview shows the
   Welcome page.
4. **Shortcuts** - Start Menu shortcut, desktop shortcut and "launch after
   install". Players get a license page only when a license file is added.
5. **Build** - review the summary and click **Build installer**. PackIt shows the
   stage, percentage and the FreeArc and Inno Setup log. You can cancel at any
   time. When it finishes, click **Open output folder**.

Save and open your settings as a small `.packit.json` project file from the top
bar (or with `Ctrl+S` and `Ctrl+O`).

![PackIt Artwork step](docs/screenshots/step3.png)

## What the finished installer does

- Installs the game into `Program Files\<Install folder name>` by default.
  Players can choose another folder.
- Shows a FreeArc extraction progress page with its own Cancel support, and
  removes partly extracted files when extraction is cancelled or fails.
- Plays the selected music on the Welcome page with a "Play music during setup"
  checkbox. Music uses the Windows MCI player (`mciSendStringW`). A music problem
  never stops the install.
- Creates the shortcuts you selected and offers to run the game at the end.
- Uninstalling removes the game's install folder.
- Silent installs (`/VERYSILENT`) skip music and the final launch option.

The installer is not code-signed. Windows SmartScreen may warn players until you
sign it with your own certificate.

![PackIt Build step](docs/screenshots/build.png)

## How it is built

```
packit/
  models.py      project settings, validation, names, JSON save/load
  discovery.py   finds the bundled FreeArc and a local ISCC.exe
  freearc.py     FreeArc command lines and console progress parsing
  images.py      built-in artwork, image fitting, icon/BMP/music placement
  iss.py         generates the Inno Setup script (including extraction code)
  builder.py     compress -> verify -> prepare art -> compile -> clean up
  theme.py       Material Design 3 color, type, shape and spacing tokens
  icons.py       outline navigation icons drawn with Pillow
  widgets.py     custom M3 Tk controls (buttons, fields, checks, switches)
  gui.py         the Tkinter wizard
vendor/freearc/  FreeArc 0.666 console tool, config, unarc.dll and licenses
tests/           tests for the core pieces, theme contrast and the GUI flow
app.pyw          double-click launcher
```

The payload is stored once as one solid FreeArc archive. The setup program uses
FreeArc's `unarc.dll` with Inno Setup's `CreateCallback` support, so players do
not need FreeArc installed. Wizard images are saved as 24-bit BMP, which works in
every Inno Setup 6.x release.

FreeArc is distributed under GPLv2; see `vendor/freearc/LICENSE.txt` and
`vendor/freearc/GPL-2.0.txt`. PackIt itself is GPLv3 (see `LICENSE`).

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

GUI tests need Tkinter and a display. They are skipped when Tkinter or a display
is not available. Theme tests check the text and control color pairs against
WCAG AA contrast. The core build tests use small fake FreeArc and ISCC programs,
so they run on Linux without Wine or Inno Setup.
