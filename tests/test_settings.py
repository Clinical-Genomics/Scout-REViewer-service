"""Test that settings come from the environment, with .env values as defaults."""

import importlib
import os
import subprocess

from fastapi.testclient import TestClient

import main
import service.generate_svg
import service.utils.settings as settings

client = TestClient(main.app)

KEY = "SRS_TEST_SETTING"
OTHER_KEY = "SRS_OTHER_TEST_SETTING"


def reload_settings_from_dotenv(monkeypatch, tmp_path, content):
    (tmp_path / ".env").write_text(content)
    monkeypatch.chdir(tmp_path)
    importlib.reload(settings)


def test_dotenv_file_is_used_as_default(monkeypatch, tmp_path):
    # GIVEN a setting only present in .env
    monkeypatch.delenv(KEY, raising=False)

    # WHEN loading settings
    reload_settings_from_dotenv(monkeypatch, tmp_path, f"{KEY}=from_file\n")

    # THEN the .env value is used
    assert settings.get_setting(KEY) == "from_file"
    monkeypatch.delenv(KEY)


def test_environment_overrides_dotenv_file(monkeypatch, tmp_path):
    # GIVEN a setting both in the environment and in .env
    monkeypatch.setenv(KEY, "from_env")

    # WHEN loading settings
    reload_settings_from_dotenv(monkeypatch, tmp_path, f"{KEY}=from_file\n")

    # THEN the environment wins
    assert settings.get_setting(KEY) == "from_env"


def test_legacy_mounted_dotenv_overrides_image_defaults(monkeypatch, tmp_path):
    # GIVEN a site .env mounted at the pre-0.3 location and the image's own .env defaults
    monkeypatch.delenv(KEY, raising=False)
    monkeypatch.delenv(OTHER_KEY, raising=False)
    legacy = tmp_path / "legacy.env"
    legacy.write_text(f"{KEY}=from_site\n")
    image_defaults = tmp_path / "image.env"
    image_defaults.write_text(f"{KEY}=from_image\n{OTHER_KEY}=from_image\n")

    # WHEN loading settings
    settings.load_settings((str(legacy), str(image_defaults)))

    # THEN the mounted site file wins, and the image defaults fill in the rest
    assert settings.get_setting(KEY) == "from_site"
    assert settings.get_setting(OTHER_KEY) == "from_image"
    monkeypatch.delenv(KEY)
    monkeypatch.delenv(OTHER_KEY)


def test_missing_dotenv_files_are_skipped(monkeypatch, tmp_path):
    # GIVEN no .env files
    monkeypatch.delenv(KEY, raising=False)

    # WHEN loading settings
    settings.load_settings((str(tmp_path / "missing.env"), str(tmp_path / "also_missing.env")))

    # THEN the setting is simply unset
    assert settings.get_setting(KEY) is None


def test_trgt_without_catalog_uses_trgt_catalog(monkeypatch, tmp_path, local_inputs):
    # GIVEN separate default catalogs for REViewer and trgt, and a request without catalog
    for name in ["reviewer_catalog.json", "trgt_repeats.bed"]:
        (tmp_path / name).write_text("data")
    monkeypatch.setenv("REV_CATALOG_PATH", str(tmp_path / "reviewer_catalog.json"))
    monkeypatch.setenv("TRGT_CATALOG_PATH", str(tmp_path / "trgt_repeats.bed"))
    inputs = {key: path for key, path in local_inputs.items() if key != "catalog"}

    commands = []

    def fake_run(cmd, **kwargs):
        commands.append(cmd)
        with open(cmd[cmd.index("--image") + 1], "w") as svg:
            svg.write("<svg/>")
        return subprocess.CompletedProcess(cmd, 0, stdout=b"")

    monkeypatch.setattr(service.generate_svg.subprocess, "run", fake_run)

    # WHEN requesting a trgt plot
    res = client.post("/trgt", json={**inputs, "locus": "TCF4"})

    # THEN trgt gets the trgt catalog, not the REViewer one
    assert res.status_code == 200
    cmd = commands[0]
    assert cmd[cmd.index("--repeats") + 1] == str(tmp_path / "trgt_repeats.bed")
    assert os.path.isfile(inputs["reads"])
