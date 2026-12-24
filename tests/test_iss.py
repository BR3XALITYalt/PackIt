from packit.images import BrandingAssets
from packit.iss import generate_iss
from packit.models import CompressionLevel, InstallerConfig


def assets(**overrides) -> BrandingAssets:
    values = dict(
        accent_hex="#14B8A6",
        icon_rel=r"assets\icon.ico",
        wizard_rel=r"assets\wizard.bmp",
        small_rel=r"assets\small.bmp",
        speaker_on_rel=r"assets\speaker_on.bmp",
        speaker_off_rel=r"assets\speaker_off.bmp",
    )
    values.update(overrides)
    return BrandingAssets(**values)


def base_config(**overrides) -> InstallerConfig:
    values = dict(
        game_name='My "Game"',
        version="2.3.4-beta",
        publisher="Acme & Sons",
        game_exe=r"bin\run.exe",
        output_dir="/tmp/out",
    )
    values.update(overrides)
    return InstallerConfig(**values)


def test_default_script_sections_and_names():
    text = generate_iss(base_config(), assets())
    assert 'AppName={#MyAppName}' in text
    assert '#define MyAppName "My ""Game"""' in text
    assert '#define MyAppPublisher "Acme & Sons"' in text
    assert "#define MyAppVersion \"2.3.4-beta\"" in text
    assert "#define MyAppExeName \"bin\\run.exe\"" in text
    assert "#define MyLinkName \"My 'Game'\"" in text
    assert "DisableWelcomePage=no" in text
    assert "WizardImageFile=assets\\wizard.bmp" in text
    assert "WizardSmallImageFile=assets\\small.bmp" in text
    assert "WelcomeTitle = '';" in text
    assert "WelcomeText = '';" in text
    assert "SetupIconFile=assets\\icon.ico" in text
    assert "VersionInfoVersion=2.3.4.0" in text
    assert 'MessagesFile: "compiler:Default.isl"' in text
    assert "LicenseFile=" not in text
    assert "[Tasks]" not in text
    assert "[Run]" in text
    assert "skipifsilent" in text
    config = base_config()
    manifest_name = f".packit-uninstall-{config.app_id}.manifest"
    assert "[UninstallDelete]" not in text
    assert 'Source: "assets\\packit_manifest.txt"; DestDir: "{app}"' in text
    assert f'DestName: "{manifest_name}"; Flags: ignoreversion; Attribs: hidden' in text
    assert f"ManifestFile = '{manifest_name}';" in text
    assert "WizardResizable" not in text


def test_insane_adds_srep_files_and_config_argument():
    text = generate_iss(base_config(compression=CompressionLevel.INSANE), assets())
    assert "HasSrep = True;" in text
    assert 'Source: "assets\\arc.ini"; DestDir: "{tmp}"; Flags: dontcopy noencryption deleteafterinstall' in text
    assert 'Source: "assets\\srep64.exe"; DestDir: "{tmp}"; Flags: dontcopy noencryption deleteafterinstall' in text
    assert "if HasSrep then" in text
    assert "ExtractTemporaryFile('arc.ini');" in text
    assert "ExtractTemporaryFile('srep64.exe');" in text
    assert "CfgArg := '-cfg' + ExpandConstant('{tmp}\\arc.ini');" in text
    assert "'-w' + ExpandConstant('{tmp}'), CfgArg, '--', ArchivePath" in text


def test_non_insane_does_not_ship_srep_files():
    text = generate_iss(base_config(), assets())
    assert "HasSrep = False;" in text
    assert 'DestName: "arc.ini"' not in text
    assert 'Source: "assets\\arc.ini"' not in text
    assert 'Source: "assets\\srep64.exe"' not in text


def test_optional_features_are_included_or_omitted():
    config = base_config(
        license_file="/docs/eula.txt", desktop_shortcut=True, start_menu_shortcut=False,
        launch_after_install=False, music_file="/audio/tune.mp3", music_loop=True,
        music_autostart=False, music_volume=80,
    )
    text = generate_iss(config, assets(music_rel=r"assets\music.mp3", music_ext=".mp3", license_rel=r"assets\license.txt"))
    assert "LicenseFile=assets\\license.txt" in text
    assert "[Tasks]" in text
    assert "desktopicon" in text
    assert "[Run]" not in text
    assert 'Name: "{group}\\{#MyLinkName}"' not in text
    assert 'Name: "{group}\\Uninstall {#MyLinkName}"' not in text
    assert 'Name: "{autodesktop}\\{#MyLinkName}"' in text
    assert "packit_music.mp3" in text
    assert "MusicFile = 'packit_music.mp3'" in text
    assert "MusicType = 'mpegvideo'" in text
    assert "MusicLoop = True" in text
    assert "MusicAutoStart = False" in text
    assert "MusicVolume = 800" in text
    assert 'Source: "assets\\speaker_on.bmp"' in text
    assert 'Source: "assets\\speaker_off.bmp"' in text
    assert 'DestName: "packit_speaker_on.bmp"' in text
    assert 'DestName: "packit_speaker_off.bmp"' in text
    assert "SpeakerOnFile = 'packit_speaker_on.bmp'" in text
    assert "SpeakerOffFile = 'packit_speaker_off.bmp'" in text


def test_no_music_variant():
    silent = generate_iss(base_config(), assets())
    assert "MusicFile = ''" in silent
    assert "MusicType = 'mpegvideo'" in silent
    assert "packit_music" not in silent
    assert "packit_speaker" not in silent
    assert "SpeakerOnFile = ''" in silent
    assert "WizardSilent" in silent


def test_installed_music_always_uses_mp3_mci_type():
    text = generate_iss(
        base_config(music_file="/audio/tune.wav", music_autostart=True),
        assets(music_rel=r"assets\music.mp3", music_ext=".mp3"),
    )
    assert "packit_music.mp3" in text
    assert "MusicType = 'mpegvideo'" in text
    assert "MusicAutoStart = True" in text
    assert "waveaudio" not in text


def test_embedded_pascal_uses_clean_extraction_and_cancel():
    code = generate_iss(base_config(music_file="/a.mp3"), assets(music_rel=r"assets\music.mp3", music_ext=".mp3"))
    assert "function FreeArcExtract(" in code
    assert "external 'FreeArcExtract@files:unarc.dll cdecl';" in code
    assert "CreateCallback(@FreeArcCallback)" in code
    assert "InnoCallback" not in code
    assert "ExtractTemporaryFile('payload.arc')" in code
    assert "ExtractTemporaryFile(MusicFile)" in code
    assert "TOutputProgressWizardPage" in code
    assert "CreateOutputProgressPage" in code
    assert "ssInstall" in code
    assert "Abort;" in code
    assert "DelTree(DestPath, True, True, True)" in code
    assert "ArcCancelCode = -10" in code
    assert "Buffer := S + #0;" in code
    assert "WizardForm.CancelButton.OnClick := @UnpackCancelButtonClick;" in code
    assert "CurPageChanged" in code
    assert "mciSendStringW@winmm.dll" in code
    assert "WizardSilent" in code
    assert "SpeakerImage: TBitmapImage" in code
    assert "SpeakerImage.Parent := WizardForm" in code
    assert "SpeakerImage.OnClick := @SpeakerClick" in code
    assert "SpeakerImage.Top := WizardForm.ClientHeight" in code
    assert "SpeakerImage.Bitmap.LoadFromFile" in code
    assert "SpeakerClick" in code
    assert "procedure RemoveInstalledFiles;" in code
    assert "CurUninstallStepChanged" in code
    assert "Lines.LoadFromFile(ManifestPath)" in code
    assert "Copy(Lines[I], 1, 2) = 'F|'" in code
    assert "Copy(Lines[I], 1, 2) = 'D|'" in code
    assert "DeleteFile(FullPath)" in code
    assert "RemoveDir(FullPath)" in code
    assert "if not FileExists(ManifestPath) then" in code


def test_no_pascal_line_starts_with_section_bracket():
    text = generate_iss(base_config(), assets(music_rel=r"assets\music.mp3", music_ext=".mp3"))
    allowed = {"[Setup]", "[Languages]", "[Tasks]", "[Files]", "[Icons]", "[Run]", "[Code]"}
    for line in text.splitlines():
        if line.startswith("["):
            assert line in allowed, line


def test_custom_welcome_text_is_added_to_the_script():
    config = base_config(
        welcome_title="Welcome to 'Glikstorm'",
        welcome_text="First line.\r\n\r\nDon't miss the second line.",
    )
    text = generate_iss(config, assets())
    assert "WelcomeTitle = 'Welcome to ''Glikstorm''';" in text
    assert (
        "WelcomeText = 'First line.'#13#10''#13#10'Don''t miss the second line.';"
        in text
    )
    assert "WizardForm.WelcomeLabel1.Caption := WelcomeTitle;" in text
    assert "WizardForm.WelcomeLabel2.Caption := WelcomeText;" in text


def test_welcome_title_uses_single_line():
    text = generate_iss(base_config(welcome_title="  Hello\n  World  "), assets())
    assert "WelcomeTitle = 'Hello World';" in text


def test_quotes_in_version_and_publisher_are_escaped():
    text = generate_iss(base_config(publisher='Bob "The Builder"', version='1.0 "beta"'), assets())
    assert '#define MyAppPublisher "Bob ""The Builder""' in text
    assert '#define MyAppVersion "1.0 ""beta"""' in text


def _pascal_call_arg_count(text: str, call_start: int) -> int:
    depth = 0
    in_string = False
    args = 1
    i = call_start
    while i < len(text):
        ch = text[i]
        if in_string:
            if ch == "'":
                if i + 1 < len(text) and text[i + 1] == "'":
                    i += 1
                else:
                    in_string = False
        elif ch == "'":
            in_string = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return args
        elif ch == "," and depth == 1:
            args += 1
        i += 1
    raise AssertionError("unclosed call")


def test_freearc_calls_match_function_parameter_count():
    for compression in CompressionLevel:
        text = generate_iss(base_config(compression=compression), assets())
        start = 0
        found = 0
        while True:
            index = text.find(":= FreeArcCmd(", start)
            if index == -1:
                break
            open_paren = index + len(":= FreeArcCmd")
            args = _pascal_call_arg_count(text, open_paren)
            assert args == 10, (compression, args, text[index:index + 200])
            found += 1
            start = index + 1
        assert found == 2
