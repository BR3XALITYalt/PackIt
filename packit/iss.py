"""Generate the Inno Setup script for a PackIt project."""

from __future__ import annotations

from .images import BrandingAssets
from .models import InstallerConfig


def _pp(value: str) -> str:
    """Quote a string for the Inno Setup preprocessor."""
    clean = (value or "").replace("\r", " ").replace("\n", " ").strip()
    return '"' + clean.replace('"', '""') + '"'


def _pascal_bool(value: bool) -> str:
    return "True" if value else "False"


def _uninstall_manifest_name(config: InstallerConfig) -> str:
    safe_id = "".join(ch for ch in config.app_id if ch.isalnum() or ch in "-_")
    return f".packit-uninstall-{safe_id or 'game'}.manifest"


def _pascal_string(value: str) -> str:
    """Quote a string for Pascal code, keeping line breaks with #13#10."""
    lines = value.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "#13#10".join("'" + line.replace("'", "''") + "'" for line in lines)


_PASCAL_CODE = r"""
[Code]
const
  ArcCancelCode = -10;
  CP_UTF8 = 65001;
  MusicFile = '__MUSIC_FILE__';
  MusicType = '__MUSIC_TYPE__';
  MusicLoop = __MUSIC_LOOP__;
  MusicAutoStart = __MUSIC_AUTOSTART__;
  MusicVolume = __MUSIC_VOLUME__;
  SpeakerOnFile = '__SPEAKER_ON_FILE__';
  SpeakerOffFile = '__SPEAKER_OFF_FILE__';
  ManifestFile = '__MANIFEST_FILE__';
  HasSrep = __HAS_SREP__;
  WelcomeTitle = __WELCOME_TITLE__;
  WelcomeText = __WELCOME_TEXT__;

function FreeArcExtract(Callback: LongWord;
  Cmd1, Cmd2, Cmd3, Cmd4, Cmd5, Cmd6, Cmd7, Cmd8, Cmd9, Cmd10: PAnsiChar): Integer;
  external 'FreeArcExtract@files:unarc.dll cdecl';

function mciSendString(lpstrCommand, lpstrReturnString: String;
  uReturnLength: Integer; hWndCallback: Integer): Integer;
  external 'mciSendStringW@winmm.dll stdcall';

function WideCharToMultiByte(CodePage: UINT; dwFlags: DWORD;
  lpWideCharStr: String; cchWideChar: Integer; lpMultiByteStr: AnsiString;
  cchMultiByte: Integer; lpDefaultCharFake: Integer;
  lpUsedDefaultCharFake: Integer): Integer;
  external 'WideCharToMultiByte@kernel32.dll stdcall';

var
  ArcTotalSize: Integer;
  ArcExtracted: Integer;
  ArcCancel: Boolean;
  ArcProgressPage: TOutputProgressWizardPage;
  MusicCheck: TNewCheckBox;
  SpeakerImage: TBitmapImage;
  MusicOpened: Boolean;
  MciReturn: String;

function GetStringAsUtf8(S: String): AnsiString;
var
  Buffer: String;
  Len: Integer;
begin
  // FreeArc expects null-terminated UTF-8 strings, so convert the terminator too.
  Buffer := S + #0;
  Len := WideCharToMultiByte(CP_UTF8, 0, Buffer, Length(Buffer), Result, 0, 0, 0);
  SetLength(Result, Len);
  WideCharToMultiByte(CP_UTF8, 0, Buffer, Length(Buffer), Result, Len, 0, 0);
end;

function FreeArcCallback(AWhat: PAnsiChar; Int1, Int2: Integer; Str: PAnsiChar): Integer;
var
  What: String;
begin
  What := AWhat;
  if What = 'origsize' then
  begin
    ArcTotalSize := Int1;
    Log(Format('FreeArc: archive holds %d MB of game files.', [ArcTotalSize]));
  end
  else if What = 'write' then
  begin
    ArcExtracted := Int1;
    if ArcTotalSize > 0 then
      ArcProgressPage.SetProgress(ArcExtracted, ArcTotalSize);
    ArcProgressPage.SetText('Extracting game files...',
      Format('%d of %d MB', [ArcExtracted, ArcTotalSize]));
  end
  else
  begin
    { Other callbacks only pump the message queue and refresh the bar. }
    if (ArcExtracted > 0) and (ArcTotalSize > 0) then
      ArcProgressPage.SetProgress(ArcExtracted, ArcTotalSize);
  end;

  if ArcCancel then
    Result := ArcCancelCode
  else
    Result := 0;
end;

function FreeArcCmd(Cmd1, Cmd2, Cmd3, Cmd4, Cmd5, Cmd6, Cmd7, Cmd8, Cmd9, Cmd10: String): Integer;
begin
  ArcCancel := False;
  try
    Result := FreeArcExtract(
      CreateCallback(@FreeArcCallback),
      GetStringAsUtf8(Cmd1), GetStringAsUtf8(Cmd2), GetStringAsUtf8(Cmd3),
      GetStringAsUtf8(Cmd4), GetStringAsUtf8(Cmd5), GetStringAsUtf8(Cmd6),
      GetStringAsUtf8(Cmd7), GetStringAsUtf8(Cmd8), GetStringAsUtf8(Cmd9),
      GetStringAsUtf8(Cmd10));
    Log(Format('FreeArc command "%s" result: %d', [Cmd1, Result]));
  except
    Log('FreeArc command failed with an exception.');
    Result := -63;
  end;
end;

function IsDirEmpty(const Dir: String): Boolean;
var
  FindRec: TFindRec;
begin
  Result := True;
  if FindFirst(Dir + '\*', FindRec) then
  try
    repeat
      if (FindRec.Name <> '.') and (FindRec.Name <> '..') then
      begin
        Result := False;
        Exit;
      end;
    until not FindNext(FindRec);
  finally
    FindClose(FindRec);
  end;
end;

procedure UnpackCancelButtonClick(Sender: TObject);
begin
  ArcCancel := True;
  ArcProgressPage.SetText('Cancelling extraction...', '');
end;

function ExtractGameArchive: Boolean;
var
  ArchivePath, DestPath, ErrorText, CfgArg: String;
  ResultCode: Integer;
  PrevCancelClick: TNotifyEvent;
  DestWasEmpty: Boolean;
begin
  Result := False;
  ArchivePath := ExpandConstant('{tmp}\payload.arc');
  DestPath := ExpandConstant('{app}');
  DestWasEmpty := IsDirEmpty(DestPath);
  CfgArg := '';
  if HasSrep then
  begin
    ExtractTemporaryFile('arc.ini');
    ExtractTemporaryFile('srep64.exe');
    CfgArg := '-cfg' + ExpandConstant('{tmp}\arc.ini');
  end;

  ExtractTemporaryFile('payload.arc');
  Log(Format('Extracting game archive to %s', [DestPath]));

  ArcProgressPage := CreateOutputProgressPage('Installing game files',
    'FreeArc unpacks the compressed game files.');
  ArcTotalSize := 0;
  ArcExtracted := 0;
  ArcProgressPage.SetProgress(0, 1);
  ArcProgressPage.Show;
  PrevCancelClick := WizardForm.CancelButton.OnClick;
  WizardForm.CancelButton.OnClick := @UnpackCancelButtonClick;
  try
    ResultCode := FreeArcCmd('l', '--', ArchivePath, '', '', '', '', '', '', '');
    if ResultCode = 0 then
    begin
      if ArcTotalSize < 1 then
        ArcTotalSize := 1;
      ArcProgressPage.SetProgress(0, ArcTotalSize);
      ArcProgressPage.SetText('Extracting game files...', '');
      ResultCode := FreeArcCmd('x', '-o+', '-dp' + DestPath,
        '-w' + ExpandConstant('{tmp}'), CfgArg, '--', ArchivePath, '', '', '', '');
    end;
    Result := ResultCode = 0;
    if not Result then
    begin
      if ArcCancel then
        ErrorText := 'Installation was cancelled. The game files were not fully installed.'
      else
        ErrorText := Format('Could not extract the game archive (FreeArc error %d).', [ResultCode]);
      Log(ErrorText);
      if DestWasEmpty then
        DelTree(DestPath, True, True, True);
      MsgBox(ErrorText, mbError, MB_OK);
    end;
  finally
    WizardForm.CancelButton.OnClick := PrevCancelClick;
    ArcProgressPage.Hide;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
  begin
    if not ExtractGameArchive then
      Abort;
  end;
end;

function MciCommand(const Command: String): Integer;
begin
  { Some Windows editions and non-Windows test environments cannot play MCI
    audio. A music problem must never stop the installation. }
  try
    SetLength(MciReturn, 255);
    Result := mciSendString(Command, MciReturn, 255, 0);
  except
    Result := -1;
  end;
end;

function OpenMusic: Boolean;
var
  Res: Integer;
begin
  Result := False;
  if (MusicFile = '') or WizardSilent then
    Exit;
  ExtractTemporaryFile(MusicFile);
  Res := MciCommand('open "' + ExpandConstant('{tmp}\' + MusicFile) + '" type ' +
    MusicType + ' alias PackItBgm');
  if Res = 0 then
  begin
    MusicOpened := True;
    MciCommand('setaudio PackItBgm volume to ' + IntToStr(MusicVolume));
    Result := True;
  end
  else
    Log(Format('Music could not be opened (MCI error %d).', [Res]));
end;

procedure StartMusic;
begin
  if not MusicOpened then
    Exit;
  MciCommand('stop PackItBgm');
  MciCommand('seek PackItBgm to start');
  if MusicLoop then
    MciCommand('play PackItBgm repeat')
  else
    MciCommand('play PackItBgm');
end;

procedure StopMusic;
begin
  if not MusicOpened then
    Exit;
  MciCommand('stop PackItBgm');
  MciCommand('seek PackItBgm to start');
end;

procedure UpdateSpeaker;
begin
  if SpeakerImage = nil then
    Exit;
  try
    if MusicCheck.Checked then
      SpeakerImage.Bitmap.LoadFromFile(ExpandConstant('{tmp}\' + SpeakerOnFile))
    else
      SpeakerImage.Bitmap.LoadFromFile(ExpandConstant('{tmp}\' + SpeakerOffFile));
    SpeakerImage.Repaint;
  except
    Log('Could not load the music button image.');
  end;
end;

procedure PositionSpeaker;
begin
  if SpeakerImage = nil then
    Exit;
  SpeakerImage.Left := ScaleX(6);
  SpeakerImage.Top := WizardForm.ClientHeight - SpeakerImage.Height - ScaleY(6);
  SpeakerImage.BringToFront;
end;

procedure MusicToggleClick(Sender: TObject);
begin
  if MusicCheck.Checked then
    StartMusic
  else
    StopMusic;
  UpdateSpeaker;
end;

procedure SpeakerClick(Sender: TObject);
begin
  if MusicCheck = nil then
    Exit;
  MusicCheck.Checked := not MusicCheck.Checked;
  MusicToggleClick(Sender);
end;

procedure InitializeWizard;
begin
  if WelcomeTitle <> '' then
    WizardForm.WelcomeLabel1.Caption := WelcomeTitle;
  if WelcomeText <> '' then
    WizardForm.WelcomeLabel2.Caption := WelcomeText;
  if not OpenMusic then
    Exit;
  MusicCheck := TNewCheckBox.Create(WizardForm);
  MusicCheck.Parent := WizardForm.WelcomePage;
  MusicCheck.Left := WizardForm.WelcomeLabel2.Left;
  MusicCheck.Top := WizardForm.WelcomeLabel2.Top + WizardForm.WelcomeLabel2.Height + ScaleY(18);
  MusicCheck.Width := ScaleX(260);
  MusicCheck.Height := ScaleY(24);
  MusicCheck.Caption := 'Play music during setup';
  MusicCheck.Checked := MusicAutoStart;
  MusicCheck.OnClick := @MusicToggleClick;
  ExtractTemporaryFile(SpeakerOnFile);
  ExtractTemporaryFile(SpeakerOffFile);
  SpeakerImage := TBitmapImage.Create(WizardForm);
  SpeakerImage.Parent := WizardForm;
  SpeakerImage.Width := ScaleX(32);
  SpeakerImage.Height := ScaleY(32);
  SpeakerImage.Stretch := True;
  SpeakerImage.Cursor := crHand;
  SpeakerImage.OnClick := @SpeakerClick;
  SpeakerImage.Visible := True;
  PositionSpeaker;
  UpdateSpeaker;
  if MusicAutoStart then
    StartMusic;
  Log(Format('Music ready: %s (volume %d)', [MusicFile, MusicVolume]));
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  { The welcome text is wrapped when the page is shown, so place the music
    checkbox below it at that point. }
  if (CurPageID = wpWelcome) and (MusicCheck <> nil) then
    MusicCheck.Top := WizardForm.WelcomeLabel2.Top + WizardForm.WelcomeLabel2.Height + ScaleY(18);
end;

procedure RemoveInstalledFiles;
var
  Lines: TStringList;
  ManifestPath, Rel, FullPath: String;
  I: Integer;
begin
  ManifestPath := ExpandConstant('{app}\' + ManifestFile);
  if not FileExists(ManifestPath) then
  begin
    Log('Uninstall manifest was not found. Extra files were kept.');
    Exit;
  end;
  Lines := TStringList.Create;
  try
    Lines.LoadFromFile(ManifestPath);
    { Delete only files that came from the game archive. }
    for I := 0 to Lines.Count - 1 do
    begin
      if Copy(Lines[I], 1, 2) = 'F|' then
      begin
        Rel := Copy(Lines[I], 3, Length(Lines[I]));
        FullPath := ExpandConstant('{app}\') + Rel;
        if not DeleteFile(FullPath) then
        begin
          if FileExists(FullPath) then
            Log(Format('Could not remove installed file: %s', [FullPath]));
        end;
      end;
    end;
    { Remove only archive folders that are empty. Extra files keep their folders. }
    for I := Lines.Count - 1 downto 0 do
    begin
      if Copy(Lines[I], 1, 2) = 'D|' then
      begin
        Rel := Copy(Lines[I], 3, Length(Lines[I]));
        FullPath := ExpandConstant('{app}\') + Rel;
        if not RemoveDir(FullPath) then
        begin
          if DirExists(FullPath) then
            Log(Format('Kept folder with extra files: %s', [FullPath]));
        end;
      end;
    end;
  finally
    Lines.Free;
  end;
  DeleteFile(ManifestPath);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RemoveInstalledFiles;
end;

procedure DeinitializeSetup;
begin
  if MusicOpened then
  begin
    MciCommand('stop PackItBgm');
    MciCommand('close PackItBgm');
    MusicOpened := False;
  end;
end;
"""


def generate_iss(config: InstallerConfig, assets: BrandingAssets) -> str:
    """Return the complete UTF-8-ready Inno Setup script text."""
    app_name = config.display_name
    publisher = config.effective_publisher
    exe_name = config.normalized_game_exe
    version = config.version.strip() or "1.0.0"
    manifest_name = _uninstall_manifest_name(config)

    lines: list[str] = [
        "; Generated by PackIt. Temporary build file.",
        f"#define MyAppName {_pp(app_name)}",
        f"#define MyAppVersion {_pp(version)}",
        f"#define MyAppPublisher {_pp(publisher)}",
        f"#define MyAppExeName {_pp(exe_name)}",
        f"#define MyInstallFolder {_pp(config.install_folder_name)}",
        f"#define MyLinkName {_pp(config.link_label)}",
        "",
        "[Setup]",
        f"AppId={{{{{config.app_id}}}}}",
        "AppName={#MyAppName}",
        "AppVersion={#MyAppVersion}",
        "AppVerName={#MyAppName} {#MyAppVersion}",
        "AppPublisher={#MyAppPublisher}",
        "DefaultDirName={autopf}\\{#MyInstallFolder}",
        "DefaultGroupName={#MyLinkName}",
        "DisableProgramGroupPage=auto",
        "AllowNoIcons=yes",
        "PrivilegesRequired=admin",
        "OutputDir=output",
        "OutputBaseFilename=Setup",
        f"SetupIconFile={assets.icon_rel}",
        f"UninstallDisplayIcon={{app}}\\{{#MyAppExeName}}",
        "Compression=lzma2/fast",
        "SolidCompression=no",
        "WizardStyle=modern",
        "WizardSizePercent=100",
        "DisableWelcomePage=no",
        f"WizardImageFile={assets.wizard_rel}",
        f"WizardSmallImageFile={assets.small_rel}",
        f"VersionInfoVersion={config.version_info_version}",
        "VersionInfoProductName={#MyAppName}",
        "VersionInfoDescription={#MyAppName} Setup",
        "VersionInfoCompany={#MyAppPublisher}",
        "ShowLanguageDialog=no",
        "SetupLogging=yes",
    ]

    if assets.license_rel:
        lines.append(f"LicenseFile={assets.license_rel}")

    lines += [
        "",
        "[Languages]",
        'Name: "english"; MessagesFile: "compiler:Default.isl"',
    ]

    if config.desktop_shortcut:
        lines += [
            "",
            "[Tasks]",
            'Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked',
        ]

    lines += [
        "",
        "[Files]",
        'Source: "assets\\unarc.dll"; DestDir: "{tmp}"; Flags: dontcopy noencryption deleteafterinstall',
        'Source: "payload.arc"; DestDir: "{tmp}"; Flags: dontcopy nocompression noencryption deleteafterinstall',
        f'Source: "assets\\packit_manifest.txt"; DestDir: "{{app}}"; DestName: "{manifest_name}"; Flags: ignoreversion; Attribs: hidden',
    ]
    if config.compression.uses_srep:
        lines += [
            'Source: "assets\\arc.ini"; DestDir: "{tmp}"; Flags: dontcopy noencryption deleteafterinstall',
            'Source: "assets\\srep64.exe"; DestDir: "{tmp}"; Flags: dontcopy noencryption deleteafterinstall',
        ]
    if assets.music_rel:
        music_name = "packit_music" + assets.music_ext
        lines.append(
            f'Source: "{assets.music_rel}"; DestDir: "{{tmp}}"; DestName: "{music_name}"; '
            "Flags: dontcopy nocompression noencryption deleteafterinstall"
        )
        if assets.speaker_on_rel and assets.speaker_off_rel:
            for source_rel, dest_name in (
                (assets.speaker_on_rel, "packit_speaker_on.bmp"),
                (assets.speaker_off_rel, "packit_speaker_off.bmp"),
            ):
                lines.append(
                    f'Source: "{source_rel}"; DestDir: "{{tmp}}"; DestName: "{dest_name}"; '
                    "Flags: dontcopy nocompression noencryption deleteafterinstall"
                )

    icon_lines: list[str] = []
    if config.start_menu_shortcut:
        icon_lines += [
            'Name: "{group}\\{#MyLinkName}"; Filename: "{app}\\{#MyAppExeName}"; WorkingDir: "{app}"',
            'Name: "{group}\\Uninstall {#MyLinkName}"; Filename: "{uninstallexe}"',
        ]
    if config.desktop_shortcut:
        icon_lines.append(
            'Name: "{autodesktop}\\{#MyLinkName}"; Filename: "{app}\\{#MyAppExeName}"; '
            'WorkingDir: "{app}"; Tasks: desktopicon'
        )
    if icon_lines:
        lines += ["", "[Icons]"] + icon_lines

    if config.launch_after_install:
        lines += [
            "",
            "[Run]",
            'Filename: "{app}\\{#MyAppExeName}"; WorkingDir: "{app}"; '
            'Description: "{cm:LaunchProgram,{#StringChange(MyLinkName, \'&\', \'&&\')}}"; '
            "Flags: nowait postinstall skipifsilent",
        ]

    if assets.music_rel:
        music_file = "packit_music" + assets.music_ext
    else:
        music_file = ""
    if assets.music_rel and assets.speaker_on_rel and assets.speaker_off_rel:
        speaker_on_file = "packit_speaker_on.bmp"
        speaker_off_file = "packit_speaker_off.bmp"
    else:
        speaker_on_file = ""
        speaker_off_file = ""
    music_type = "mpegvideo"

    welcome_title = " ".join(config.welcome_title.split())
    welcome_text = config.welcome_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    code = (
        _PASCAL_CODE
        .replace("__MUSIC_FILE__", music_file)
        .replace("__MUSIC_TYPE__", music_type)
        .replace("__MUSIC_LOOP__", _pascal_bool(config.music_loop))
        .replace("__MUSIC_AUTOSTART__", _pascal_bool(config.music_autostart))
        .replace("__MUSIC_VOLUME__", str(max(0, min(100, int(config.music_volume))) * 10))
        .replace("__SPEAKER_ON_FILE__", speaker_on_file)
        .replace("__SPEAKER_OFF_FILE__", speaker_off_file)
        .replace("__MANIFEST_FILE__", manifest_name)
        .replace("__HAS_SREP__", _pascal_bool(config.compression.uses_srep))
        .replace("__WELCOME_TITLE__", _pascal_string(welcome_title))
        .replace("__WELCOME_TEXT__", _pascal_string(welcome_text))
    )
    lines.append(code.strip("\n"))
    return "\r\n".join(lines) + "\r\n"
