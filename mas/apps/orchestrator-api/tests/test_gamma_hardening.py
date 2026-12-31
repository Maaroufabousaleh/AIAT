from pathlib import Path

import yaml


def test_compose_does_not_mount_the_docker_socket() -> None:
    compose_path = Path(__file__).resolve().parents[3] / "infra" / "compose" / "docker-compose.yml"
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

    socket_mounts: list[tuple[str, str]] = []
    for service_name, service in compose["services"].items():
        for volume in service.get("volumes", []) or []:
            if isinstance(volume, str) and "/var/run/docker.sock" in volume:
                socket_mounts.append((service_name, volume))

    assert [name for name, _ in socket_mounts] == ["sandbox-executor"]
    executor = compose["services"]["sandbox-executor"]
    assert executor["networks"] == ["sandbox_control"]
    for agent_service in ("orchestrator-api", "tool-service"):
        assert agent_service not in [name for name, _ in socket_mounts]
    assert compose["networks"]["sandbox_control"].get("internal") is True


def test_orchestrator_and_tool_service_share_minio_credentials() -> None:
    # Writer (tool-service) and reader (orchestrator-api) must interpolate
    # identical MinIO credentials; a divergent MINIO_SECRET_KEY (e.g. falling
    # back to a raw .env value) makes every object read fail signature checks.
    compose_path = Path(__file__).resolve().parents[3] / "infra" / "compose" / "docker-compose.yml"
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

    expected = {
        "MINIO_ENDPOINT": "http://minio:9000",
        "MINIO_ACCESS_KEY": "mas_agent",
        "MINIO_SECRET_KEY": "${MINIO_ROOT_PASSWORD}",
        "MINIO_BUCKET": "mas-agents",
    }
    envs = {
        name: compose["services"][name]["environment"]
        for name in ("orchestrator-api", "tool-service")
    }
    for key, value in expected.items():
        assert envs["orchestrator-api"][key] == value
        assert envs["tool-service"][key] == value


def test_worker_network_has_only_required_service_gateways() -> None:
    compose_path = Path(__file__).resolve().parents[3] / "infra" / "compose" / "docker-compose.yml"
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

    assert compose["x-team-defaults"]["networks"] == ["workers"]
    required = {
        "message-router",
        "tool-service",
        "litellm",
        "orchestrator-api",
    }
    assert all("workers" in compose["services"][name]["networks"] for name in required)
    assert "workers" not in compose["services"]["redis"]["networks"]
    assert "workers" not in compose["services"]["postgres"]["networks"]
    assert "workers" not in compose["services"]["pgbouncer"]["networks"]
    assert "workers" not in compose["services"]["minio"]["networks"]
    assert "workers" not in compose["services"]["opencode-runtime"]["networks"]

    team_env = compose["x-team-env"]
    assert "PGBOUNCER_DSN" not in team_env
    assert all(not key.startswith("MINIO_") for key in team_env)
    assert "MAS_API_KEY" not in team_env
    assert "AIAT_CEO_API_KEY" not in team_env
    team_services = [
        name for name in compose["services"] if name.startswith("team-")
    ]
    assert team_services
    assert all("MAS_API_KEY" not in compose["services"][name]["environment"] for name in team_services)
    assert "AIAT_CEO_API_KEY" in compose["services"]["team-exec-ceo"]["environment"]
    assert "AIAT_WORKER_API_KEY" not in compose["services"]["team-exec-ceo"]["environment"]
    assert all(
        "AIAT_CEO_API_KEY" not in compose["services"][name]["environment"]
        for name in team_services
        if name != "team-exec-ceo"
    )


def test_egress_and_scoped_workspace_are_preserved() -> None:
    compose_path = Path(__file__).resolve().parents[3] / "infra" / "compose" / "docker-compose.yml"
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

    assert "public" in compose["services"]["tool-service"]["networks"]
    assert "public" in compose["services"]["orchestrator-api"]["networks"]
    tool = compose["services"]["tool-service"]
    # Scoped writes stay confined to one root, now on the aiat-owned persistent
    # volume instead of the host-owned repo bind (unwritable by uid 10001).
    assert tool["environment"]["TOOL_WORKSPACE_ROOT"] == "/opencode-workspace/projects"
    assert tool["volumes"] == [
        "${AIAT_WORKSPACE_ROOT:-../../..}:/workspace",
        "opencode_workspace:/opencode-workspace",
        "browser_profiles:/var/lib/aiat/browser-profiles",
    ]


def test_opencode_workspace_is_initialized_for_the_runtime_user() -> None:
    compose_path = Path(__file__).resolve().parents[3] / "infra" / "compose" / "docker-compose.yml"
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

    initializer = compose["services"]["opencode-workspace-init"]
    assert initializer["user"] == "0:0"
    assert initializer["network_mode"] == "none"
    assert initializer["volumes"] == [
        "opencode_workspace:/workspace",
        "browser_profiles:/browser-profiles",
    ]
    assert (
        "chown -R 10001:10001 /workspace /browser-profiles"
        in initializer["command"][-1]
    )
    for service_name in ("tool-service", "opencode-runtime"):
        dependency = compose["services"][service_name]["depends_on"]["opencode-workspace-init"]
        assert dependency == {"condition": "service_completed_successfully"}


def test_prometheus_uses_orchestrator_api_secret() -> None:
    compose_dir = Path(__file__).resolve().parents[3] / "infra" / "compose"
    dev_compose = yaml.safe_load((compose_dir / "docker-compose.dev.yml").read_text(encoding="utf-8"))
    prometheus = yaml.safe_load((compose_dir / "prometheus.yml").read_text(encoding="utf-8"))

    assert dev_compose["services"]["prometheus"]["secrets"] == ["orchestrator_api_key"]
    assert dev_compose["secrets"]["orchestrator_api_key"]["environment"] == "MAS_API_KEY"
    job = next(job for job in prometheus["scrape_configs"] if job["job_name"] == "orchestrator-api")
    assert job["authorization"]["credentials_file"] == "/run/secrets/orchestrator_api_key"


def test_level_a_orchestrator_and_tool_service_share_minio_credentials() -> None:
    # Level-A mirrors the production block: the orchestrator reads promoted
    # artifact blobs, so it needs the same MinIO env as the tool-service
    # writer; absent/divergent values make document preview/download 502.
    compose_path = (
        Path(__file__).resolve().parents[3] / "infra" / "compose" / "level-a-opencode-integrated.yml"
    )
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

    expected = {
        "MINIO_ENDPOINT": "http://minio:9000",
        "MINIO_ACCESS_KEY": "aiat_level_a_artifacts",
        "MINIO_SECRET_KEY": "${AIAT_LEVEL_A_MINIO_ARTIFACT_PASSWORD:?runner must generate a disposable artifact-store password}",
        "MINIO_BUCKET": "mas-agents",
    }
    envs = {
        name: compose["services"][name]["environment"]
        for name in ("orchestrator-api", "tool-service")
    }
    for key, value in expected.items():
        assert envs["orchestrator-api"][key] == value
        assert envs["tool-service"][key] == value
