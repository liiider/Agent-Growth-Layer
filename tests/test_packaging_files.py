from pathlib import Path

import yaml


def test_dockerfile_installs_after_copying_source() -> None:
    dockerfile = Path("Dockerfile").read_text(encoding="utf-8").splitlines()

    install_index = dockerfile.index('RUN pip install --no-cache-dir ".[server]"')
    server_copy_index = dockerfile.index("COPY server ./server")
    sdk_copy_index = dockerfile.index("COPY sdk ./sdk")

    assert server_copy_index < install_index
    assert sdk_copy_index < install_index
    assert dockerfile.index("COPY templates ./templates") < install_index
    assert dockerfile.index("COPY skills ./skills") < install_index


def test_embedded_dependencies_do_not_require_a_web_server() -> None:
    import tomllib

    config = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    server = config["project"]["optional-dependencies"]["server"]
    for name in ("fastapi", "uvicorn"):
        assert any(item.startswith(name) for item in server)
        assert not any(item.startswith(name) for item in config["project"]["dependencies"])
    assert config["tool"]["setuptools"]["package-data"]["server._seeds"] == ["*.yaml"]
    assert config["tool"]["setuptools"]["package-data"]["agent_growth._skill"] == ["SKILL.md"]
    assert config["project"]["scripts"]["agl"] == "agent_growth.cli:main"
    assert "mcp" in config["project"]["optional-dependencies"]
    assert not any(item.startswith("mcp") for item in config["project"]["dependencies"])


def test_server_and_installable_clients_share_the_release_version():
    import json
    import tomllib

    from server import __version__
    from server.main import app

    py = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    assert __version__ == py["project"]["version"] == app.version
    for name in ("package.json", "package-lock.json"):
        js = json.loads((Path("sdk/javascript") / name).read_text(encoding="utf-8"))
        assert js["version"] == __version__


def test_source_distribution_includes_the_standalone_example_without_partial_tests():
    manifest = Path("MANIFEST.in").read_text(encoding="utf-8").splitlines()
    assert "include examples/embedded_growth.py" in manifest
    assert "prune tests" in manifest
    assert Path("examples/embedded_growth.py").is_file()


def test_dockerignore_excludes_generated_outputs() -> None:
    dockerignore = Path(".dockerignore").read_text(encoding="utf-8")

    assert "data" in dockerignore
    assert "sdk/javascript/node_modules" in dockerignore
    assert "sdk/javascript/dist" in dockerignore
    assert "__pycache__" in dockerignore


def test_compose_exposes_local_service_only_and_accepts_an_optional_audit_token() -> None:
    compose = yaml.safe_load(Path("docker-compose.yml").read_text(encoding="utf-8"))
    api = compose["services"]["api"]
    assert api["ports"] == ["127.0.0.1:8000:8000"]
    assert api["environment"]["AGL_AUDIT_TOKEN"] == "${AGL_AUDIT_TOKEN:-}"


def test_compose_exposes_only_documented_settings_and_keeps_example_defaults() -> None:
    api = yaml.safe_load(Path("docker-compose.yml").read_text(encoding="utf-8"))["services"]["api"]
    settings = dict(line.split("=", 1) for line in Path(".env.example").read_text(
        encoding="utf-8",
    ).splitlines() if line.startswith("AGL_"))
    assert "env_file" not in api
    assert api["environment"] == {k: "${" + k + ":-" + v + "}" for k, v in settings.items()}
    excluded = set(Path(".dockerignore").read_text(encoding="utf-8").splitlines())
    assert {"benchmark", "docs", "research", "scripts", "tests", ".env", "data"} <= excluded
