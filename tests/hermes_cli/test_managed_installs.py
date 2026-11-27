from types import SimpleNamespace
from unittest.mock import patch

import pytest

from hermes_cli.config import (
    format_managed_message,
    get_managed_system,
    recommended_update_command,
)
from hermes_cli.main import cmd_update
from tools.skills_hub import OptionalSkillSource


def test_get_managed_system_homebrew(monkeypatch):
    monkeypatch.setenv("HERMES_MANAGED", "homebrew")

    assert get_managed_system() == "Homebrew"
    assert recommended_update_command() == "brew upgrade hermes-agent"


def test_format_managed_message_homebrew(monkeypatch):
    monkeypatch.setenv("HERMES_MANAGED", "homebrew")

    message = format_managed_message("update Hermes Agent")

    assert "managed by Homebrew" in message
    assert "brew upgrade hermes-agent" in message


def test_recommended_update_command_defaults_to_hermes_update(monkeypatch):
    monkeypatch.delenv("HERMES_MANAGED", raising=False)

    # Also short-circuit the .managed marker path — CI runners may have an
    # ambient ~/.hermes/.managed if a prior test left HERMES_HOME pointing
    # somewhere with that marker, which would make get_managed_update_command()
    # return "Update your Nix flake input ..." instead of falling through to
    # detect_install_method().
    with patch("hermes_cli.config.get_managed_update_command", return_value=None), \
         patch("hermes_cli.config.detect_install_method", return_value="git"):
        assert recommended_update_command() == "hermes update"


def test_cmd_update_blocks_managed_homebrew(monkeypatch, capsys):
    monkeypatch.setenv("HERMES_MANAGED", "homebrew")

    with patch("hermes_cli.main.subprocess.run") as mock_run:
        cmd_update(SimpleNamespace())

    assert not mock_run.called
    captured = capsys.readouterr()
    assert "managed by Homebrew" in captured.err
    assert "brew upgrade hermes-agent" in captured.err


def test_homelab_update_uses_release_marker_without_locking_profile(monkeypatch, tmp_path, capsys):
    from hermes_cli import config
    from hermes_cli.banner import check_for_updates

    releases = tmp_path / "releases"
    venv = releases / "selected-build" / "venv"
    venv.mkdir(parents=True)
    monkeypatch.setattr(config, "_HOMELAB_RELEASES", releases)
    monkeypatch.setattr(config.sys, "prefix", str(venv))
    monkeypatch.setattr(config, "get_managed_system", lambda: None)
    assert config.get_homelab_update_command() is None
    (venv.parent / "release-marker").write_text("verified release\n", encoding="utf-8")
    assert config.is_managed() is False
    assert recommended_update_command() == "just update hermes"
    with patch("hermes_cli.banner.check_via_pypi") as check_pypi:
        assert check_for_updates() is None
    check_pypi.assert_not_called()

    for check in (False, True):
        with patch("hermes_cli.main._cmd_update_impl") as update, pytest.raises(SystemExit) as exc:
            cmd_update(SimpleNamespace(check=check))
        assert exc.value.code == 1
        update.assert_not_called()
        assert "just update hermes" in capsys.readouterr().err

    # A marker from another installation is not a profile-level toggle.
    other = tmp_path / "other" / "venv"
    other.mkdir(parents=True)
    (other.parent / "release-marker").touch()
    monkeypatch.setattr(config.sys, "prefix", str(other))
    assert config.get_homelab_update_command() is None


def test_optional_skill_source_honors_env_override(monkeypatch, tmp_path):
    optional_dir = tmp_path / "optional-skills"
    optional_dir.mkdir()
    monkeypatch.setenv("HERMES_OPTIONAL_SKILLS", str(optional_dir))

    source = OptionalSkillSource()

    assert source._optional_dir == optional_dir
