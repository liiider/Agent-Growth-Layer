from pathlib import Path

import yaml


def test_dockerfile_installs_after_copying_source() -> None:
    dockerfile = Path("Dockerfile").read_text(encoding="utf-8").splitlines()

    install_index = dockerfile.index("RUN pip install --no-cache-dir .")
    server_copy_index = dockerfile.index("COPY server ./server")
    sdk_copy_index = dockerfile.index("COPY sdk ./sdk")

    assert server_copy_index < install_index
    assert sdk_copy_index < install_index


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
