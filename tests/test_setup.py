import re
from io import StringIO
from unittest.mock import Mock

import pytest
from dotenv import dotenv_values

from assistant.windows import load_api_settings
from scripts import init_env, run_sfera, setup_erp_reader


def test_env_sync():
    template = (init_env.ROOT / ".env.example").read_text(encoding="utf-8")
    current = "# lokalne\nAPI_TOKEN=keep\nERP_ODBC='custom'\nSFERA_WRITES=1\nEXTRA=yes\n"
    updated = init_env.synchronize(template, current)
    assert updated.startswith(current)
    assert init_env.synchronize(template, updated) == updated
    settings = dotenv_values(stream=StringIO(updated))
    assert settings["LLM_MODEL"] == "qwen3:4b-instruct"
    assert settings["LLM_BASE_URL"] == "http://llm:11434/v1"
    assert settings["LLM_API_KEY"] == ""
    assert settings["API_TOKEN"] == "keep"
    assert settings["SFERA_WRITES"] == "1"
    assert settings["ERP_ODBC"] == "custom"
    fresh = dotenv_values(stream=StringIO(init_env.synchronize(template, None)))
    assert fresh["ERP_ODBC"] == ""
    assert fresh["SFERA_WRITES"] == "0"
    assert fresh["SFERA_OPERATOR"] == fresh["SFERA_PASSWORD"] == ""
    assert len({fresh[k] for k in init_env.SECRETS if len(fresh[k]) == 64}) == len(init_env.SECRETS)


def test_concurrent_edit(tmp_path):
    env = tmp_path / ".env"
    env.write_text("OTHER=1\n", encoding="utf-8")
    with pytest.raises(RuntimeError):
        init_env.save_env(env, "NEW=1\n", "OTHER=0\n")
    assert env.read_text(encoding="utf-8") == "OTHER=1\n"
    assert list(tmp_path.iterdir()) == [env]


def test_replace_example_only():
    example = (
        "ERP_ODBC='Driver={ODBC Driver 18 for SQL Server};Server=tcp:host.docker.internal,1433;"
        "Database=Nexo_Demo_2;UID=assistant_ro;PWD=UZUPELNIJ;Encrypt=yes;"
        "TrustServerCertificate=no;ApplicationIntent=ReadOnly'\n"
    )
    for source in ("ERP_ODBC=\n", example):
        assert setup_erp_reader.configure_odbc(source, "custom") == "ERP_ODBC='custom'\n"
    for source in ("", "ERP_ODBC=\nERP_ODBC=\n", example.replace("UZUPELNIJ", "existing")):
        with pytest.raises(ValueError):
            setup_erp_reader.configure_odbc(source, "custom")


def test_reader_scope():
    source = (init_env.ROOT / "assistant/erp.py").read_text(encoding="utf-8")
    assert set(re.findall(r"ModelDanychContainer\.(\w+)", source)) == set(setup_erp_reader.TABLES)
    with pytest.raises(ValueError):
        setup_erp_reader.connection("localhost", 1433, "demo;UID=other", False)


@pytest.mark.parametrize(
    ("login", "password"), [("", ""), ("test", ""), ("test", "x${API_TOKEN}# !")]
)
def test_sfera_login_only_in_adapter(tmp_path, monkeypatch, login, password):
    import os

    (tmp_path / "Bin").mkdir()
    (tmp_path / "Bin/InsERT.Moria.Sfera.dll").touch()
    path = tmp_path / ".env"
    path.write_text(
        "SFERA_WRITES=1\nSFERA_TOKEN=local\nSFERA_SERVER=test\nSFERA_DATABASE=demo\n"
        f"SFERA_OPERATOR={login}\nSFERA_PASSWORD='{password}'\nAPI_TOKEN=private\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(run_sfera, "EXE", path)
    monkeypatch.setattr(os, "environ", {"NEXO_SDK": str(tmp_path), "API_TOKEN": "from-shell"})
    ask = Mock(return_value="test")
    secret = Mock(return_value="entered")
    monkeypatch.setattr("builtins.input", ask)
    monkeypatch.setattr(run_sfera, "getpass", secret)
    load_api_settings(path)
    assert os.environ["API_TOKEN"] == "from-shell"
    assert os.environ["SFERA_TOKEN"] == "local"
    assert "SFERA_OPERATOR" not in os.environ and "SFERA_PASSWORD" not in os.environ
    settings = run_sfera.adapter_env(path)
    assert "API_TOKEN" not in settings
    assert settings["SFERA_OPERATOR"] == "test"
    assert settings["SFERA_PASSWORD"] == (password or "entered")
    assert ask.called == (not login)
    assert secret.called == (not password)
    assert "entered" not in path.read_text(encoding="utf-8")
