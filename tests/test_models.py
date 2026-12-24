from pathlib import Path

from packit.audio import DEFAULT_MP3_LEVEL
from packit.models import (
    CompressionLevel,
    InstallerConfig,
    normalize_game_exe,
    sanitize_file_name,
)


def make_game(tmp_path: Path) -> Path:
    game = tmp_path / "My Game"
    game.mkdir()
    (game / "run.exe").write_bytes(b"MZ")
    return game


def test_compression_levels():
    assert CompressionLevel.FAST.flag == "-m3"
    assert CompressionLevel.BALANCED.flag == "-m5"
    assert CompressionLevel.MAXIMUM.flag == "-m7"
    assert CompressionLevel.INSANE.flag == "-msrep64+lzma:512m:max"
    assert CompressionLevel.INSANE.title == "Insane"
    assert CompressionLevel.INSANE.uses_srep is True
    assert CompressionLevel.MAXIMUM.uses_srep is False
    assert CompressionLevel.BALANCED.title == "Balanced"
    assert CompressionLevel.BALANCED.badge == "-m5, solid"
    assert CompressionLevel.INSANE.badge == "srep + LZMA, 512 MB, solid"


def test_sanitize_file_name_cleans_windows_names():
    assert sanitize_file_name('My "Game": Part 1?') == "My -Game- Part 1"
    assert sanitize_file_name("   ...   ") == "Game"
    assert sanitize_file_name("CON") == "CON-App"
    assert sanitize_file_name("Star/Quest", "") == "Star-Quest"
    assert sanitize_file_name("", "") == ""
    assert len(sanitize_file_name("x" * 300)) == 100


def test_normalize_game_exe():
    assert normalize_game_exe(r".\bin\game.exe") == r"bin\game.exe"
    assert normalize_game_exe('"bin/game.exe"') == r"bin\game.exe"
    assert normalize_game_exe("  run.EXE ") == "run.EXE"


def test_derived_names_and_determinism(tmp_path):
    game = make_game(tmp_path)
    config = InstallerConfig(
        game_dir=str(game),
        game_exe="run.exe",
        game_name='My "Game"',
        version="2.3.4-beta",
        output_dir=str(tmp_path / "out"),
    )
    assert config.display_name == 'My "Game"'
    assert config.effective_publisher == 'My "Game"'
    assert config.install_folder_name == "My -Game"
    assert config.installer_slug == "My -Game-Setup"
    assert config.installer_filename == "My -Game-Setup.exe"
    assert config.link_label == "My 'Game'"
    assert config.app_id == config.app_id
    assert len(config.app_id) == 36
    other = InstallerConfig(installer_name="other")
    assert other.app_id != config.app_id
    assert config.version_info_version == "2.3.4.0"


def test_installer_name_accepts_exe_suffix():
    config = InstallerConfig(game_name="", installer_name="Cool Game.exe", version="1.0")
    assert config.installer_filename == "Cool Game.exe"
    assert config.install_folder_name == "Game"


def test_validate_game_ok(tmp_path):
    game = make_game(tmp_path)
    config = InstallerConfig(
        game_dir=str(game), game_exe="run.exe", game_name="Quest", version="1.0",
        publisher="Acme", install_folder="Quest", installer_name="Quest-Setup",
        output_dir=str(tmp_path / "out"),
    )
    assert config.validate() == []


def test_validate_game_reports_problems(tmp_path):
    game = make_game(tmp_path)
    config = InstallerConfig(
        game_dir=str(game), game_exe="../escape.exe", game_name="", version="",
        output_dir=str(game / "output"),
    )
    errors = "\n".join(config.validate_game())
    assert "Enter a game title." in errors
    assert "Enter a version" in errors
    assert "relative path" in errors
    assert "outside the game folder" in errors


def test_validate_missing_exe_and_output_is_file(tmp_path):
    game = make_game(tmp_path)
    output = tmp_path / "out.txt"
    output.write_text("x")
    config = InstallerConfig(
        game_dir=str(game), game_exe="missing.exe", game_name="Quest", version="1.0",
        output_dir=str(output),
    )
    errors = "\n".join(config.validate_game())
    assert "game executable was not found" in errors
    assert "output path is a file" in errors


def test_validate_branding(tmp_path):
    wav = tmp_path / "tune.wav"
    wav.write_bytes(b"RIFF")
    ogg = tmp_path / "tune.ogg"
    ogg.write_bytes(b"OggS")
    config = InstallerConfig(
        brand_color="blue", music_file=str(ogg), license_file=str(tmp_path / "missing.txt"),
        wizard_image=str(tmp_path / "missing.png"),
    )
    errors = "\n".join(config.validate_branding())
    assert "Brand color must be a hex color" in errors
    assert "Wizard image file was not found" in errors
    assert "License file was not found" in errors
    assert "Music file" not in errors
    config.brand_color = "#3B82F6"
    config.license_file = ""
    config.wizard_image = ""
    assert config.validate_branding() == []
    config.music_file = str(wav)
    assert config.validate_branding() == []
    config.music_file = str(tmp_path / "missing.mp3")
    assert "Music file was not found" in "\n".join(config.validate_branding())


def test_game_exe_is_allowed_for_icon_and_logo_only(tmp_path):
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")
    config = InstallerConfig(icon_file=str(exe), small_image=str(exe), wizard_image=str(exe))
    errors = "\n".join(config.validate_branding())
    assert "Wizard image uses an unsupported file type" in errors
    assert "Icon" not in errors
    assert "Small image" not in errors


def test_round_trip_json():
    config = InstallerConfig(
        game_dir="/games/quest", game_exe="quest.exe", game_name="Quest", version="2.0",
        publisher="Studio", install_folder="Quest", installer_name="Quest-Setup",
        output_dir="/out", compression=CompressionLevel.MAXIMUM, verify_archive=False,
        brand_color="#8B5CF6", icon_file="/a.ico", wizard_image="/b.png",
        small_image="/c.png", welcome_title="Welcome to Quest", welcome_text="Line one\nLine two",
        license_file="/d.txt", music_file="/e.mp3", music_v_level=7,
        music_loop=False, music_autostart=False, music_volume=75,
        start_menu_shortcut=False, desktop_shortcut=True, launch_after_install=False,
        iscc_path="/tools/ISCC.exe",
    )
    data = config.to_dict()
    assert data["compression"] == "maximum"
    assert data["welcome_text"] == "Line one\nLine two"
    assert data["music_v_level"] == 7
    assert InstallerConfig.from_dict(data) == config


def test_from_dict_is_forgiving():
    config = InstallerConfig.from_dict({
        "game_name": "Quest",
        "compression": "turbo",
        "music_volume": 999,
        "music_v_level": "bad",
        "unknown_key": "ignored",
        "publisher": None,
        "desktop_shortcut": 1,
    })
    assert config.game_name == "Quest"
    assert config.compression is CompressionLevel.BALANCED
    assert config.music_volume == 100
    assert config.music_v_level == DEFAULT_MP3_LEVEL
    assert config.publisher == ""
    assert config.desktop_shortcut is True
    config = InstallerConfig.from_dict({"music_v_level": 99})
    assert config.music_v_level == 9
    bad_level = InstallerConfig(music_v_level=10)
    assert "MP3 V level" in "\n".join(bad_level.validate_branding())
