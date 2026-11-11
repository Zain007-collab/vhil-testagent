import pytest
from click.testing import CliRunner

import run as cli


def test_repository_settings_supply_baseline_defaults():
    settings = cli._load_b0_settings()
    assert settings == {"model": "claude-sonnet-4-6", "max_tokens": 2048, "temperature": 0.0}


@pytest.mark.parametrize("body", [
    "model: {}\n",
    "model: {name: m}\nbaseline: {b0: {max_tokens: 0, temperature: 0}}\n",
    "model: {name: m}\nbaseline: {b0: {max_tokens: 10, temperature: 2}}\n",
])
def test_invalid_settings_are_rejected(tmp_path, body):
    path = tmp_path / "settings.yaml"
    path.write_text(body)
    with pytest.raises(ValueError):
        cli._load_b0_settings(path)


def test_cli_passes_settings_to_baseline(monkeypatch):
    seen = {}
    original = cli.run_baseline_b0

    def fake_run(**kwargs):
        seen.update(kwargs)
        return original(task=kwargs["task"], mock_mode=True)

    monkeypatch.setattr(cli, "run_baseline_b0", fake_run)
    monkeypatch.setattr(cli, "B0_SETTINGS", {"model": "m", "max_tokens": 77, "temperature": 0.5})
    CliRunner().invoke(cli.main, ["--mock"])
    assert seen["max_tokens"] == 77
    assert seen["temperature"] == 0.5
