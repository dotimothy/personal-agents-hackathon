import json

import pytest

from backend.integrations import photon_config as config


@pytest.fixture
def profile(monkeypatch, tmp_path):
    for key in config.FIELDS.values():
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("RECOUP_PHOTON_ENABLED", "1")
    path = tmp_path / "photon.json"
    monkeypatch.setattr(config, "CONFIG_FILE", path)
    return path


def synthetic_values():
    return {key: f"fixture_{field}" for field, key in config.FIELDS.items()}


def test_existing_sponsor_format_and_env_override(monkeypatch, profile):
    values = synthetic_values()
    profile.write_text(json.dumps({key: values[key] for key in ("PHOTON_API_KEY", "PHOTON_PROJECT_ID")}))
    profile.chmod(0o600)
    for key, value in values.items():
        if key != "PHOTON_API_KEY":
            monkeypatch.setenv(key, value)
    monkeypatch.setenv("PHOTON_PROJECT_ID", "fixture_override")
    loaded = config.load_config()
    assert loaded.api_key == values["PHOTON_API_KEY"]
    assert loaded.project_id == "fixture_override"
    assert config.status()["configured"]
    assert "fixture_" not in repr(loaded) + str(loaded) + json.dumps(config.status())


def test_disabled_does_not_read_profile(monkeypatch, profile):
    monkeypatch.delenv("RECOUP_PHOTON_ENABLED")
    monkeypatch.setattr(config, "_read_profile", lambda: pytest.fail("Disabled runtime read a profile"))
    assert config.load_config() is None
    assert config.status() == dict(enabled=False, configured=False, missing_fields=[], error=None)


def test_partial_configuration_reports_field_names(monkeypatch, profile):
    monkeypatch.setenv("PHOTON_PROJECT_ID", "fixture_project")
    assert config.load_config() is None
    report = config.status()
    assert set(report["missing_fields"]) == set(config.FIELDS.values()) - {"PHOTON_PROJECT_ID"}
    assert "fixture_project" not in json.dumps(report)


@pytest.mark.parametrize(("mode", "content"), [(0o644, "{}"), (0o600, "fixture_secret"), (0o600, "[]")])
def test_unreadable_profiles_fail_closed(profile, mode, content):
    profile.write_text(content)
    profile.chmod(mode)
    assert config.load_config() is None
    assert config.status()["error"]
    assert "fixture_secret" not in json.dumps(config.status())


@pytest.mark.parametrize(("field", "bad"), [("PHOTON_API_KEY", "fixture_key\r\n"),
                                           ("PHOTON_SPACE_ID", "../fixture_space"),
                                           ("PHOTON_AGENT_ID", "fixture_peer_id")])
def test_invalid_or_ambiguous_binding(monkeypatch, profile, field, bad):
    for key, value in synthetic_values().items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv(field, bad)
    assert config.load_config() is None
    assert field in config.status()["error"]
    assert "fixture_" not in json.dumps(config.status())
