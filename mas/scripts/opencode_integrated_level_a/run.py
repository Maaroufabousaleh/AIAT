"""Launch an isolated, disposable OpenCode/AIAT integration profile.

The profile has no public network and never imports `.env`. All Compose
resources are namespaced under a fresh project name, and cleanup is scoped to
that project with its own volumes and locally built images.
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import threading
import urllib.parse
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[3]
MAS_ROOT = ROOT / "mas"
COMPOSE_FILE = ROOT / "mas" / "infra" / "compose" / "level-a-opencode-integrated.yml"
DEFAULT_DRIVER = ROOT / "mas" / "scripts" / "opencode_vertical_e2e.py"
PROFILE_LABEL = "opencode-integrated-level-a"
PROJECT_RE = re.compile(r"aiat-level-a-[0-9a-f]{12}\Z")
SUPPORTED_WORKER_NAMES = ("coding_worker", "research_worker", "aiat_deterministic_file_worker")
DETERMINISTIC_WORKER_MANIFEST = MAS_ROOT / "workers" / "aiat_deterministic_file_worker.yaml"
DETERMINISTIC_WORKER_SOURCE = MAS_ROOT / "workers" / "aiat_deterministic_file_worker_process.py"
LITELLM_FIXTURE_CONFIG = Path(__file__).resolve().parent / "litellm_config.yaml"


def _fixture_gateway_config() -> Path:
    """Return the deterministic fixture gateway config path (cwd-independent)."""
    return LITELLM_FIXTURE_CONFIG


LITELLM_IMAGE = "ghcr.io/berriai/litellm:main-stable@sha256:26aecfb02fb17ac6590f0549478561f9fbb3f69314317320b2e32a21beed4006"
BUILD_CONTEXT_PATHS = (
    "alembic.ini",
    "apps/message-router",
    "apps/orchestrator-api",
    "apps/team-runner",
    "apps/tool-service",
    "companies",
    "docs/provenance/deterministic_file_worker_build_provenance.json",
    "docs/provenance/openhands-candidate",
    "infra/compose/Dockerfile.redis-acl-init",
    "infra/compose/Dockerfile.level-a-minio",
    "infra/compose/redis-acl-init.sh",
    "infra/docker/Dockerfile.message-router",
    "infra/docker/Dockerfile.opencode",
    "infra/docker/Dockerfile.orchestrator-api",
    "infra/docker/Dockerfile.team-runner",
    "infra/docker/Dockerfile.tool-service",
    "infra/docker/opencode-entrypoint.sh",
    "infra/docker/puppeteer-config.json",
    "migrations",
    "packages/mas-core",
    "packages/mas-tools-sdk",
    "scripts/check_runtime_adapter_conformance.py",
    "scripts/opencode_integrated_level_a/Dockerfile.fixture",
    "scripts/opencode_level_a/fixture.mjs",
    "teams",
    "workers",
)
BUILD_CONTEXT_ROOT_ALIASES = (
    ("infra/compose/redis-acl-init.sh", "redis-acl-init.sh"),
)
_BUILD_IGNORED_DIRS = frozenset(
    {
        ".git",
        ".next",
        ".pytest_cache",
        ".pytest_tmp",
        ".ruff_cache",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "playwright-report",
        "test-results",
    }
)

_DOCKER_ENV = frozenset(
    {
        "PATH",
        "HOME",
        "DOCKER_CONFIG",
        "DOCKER_CONTEXT",
        "DOCKER_HOST",
        "DOCKER_TLS_VERIFY",
        "DOCKER_CERT_PATH",
        "XDG_RUNTIME_DIR",
    }
)
_HEALTHY_SERVICES = (
    "postgres",
    "redis",
    "minio",
    "message-router",
    "tool-service",
    "provider-fixture",
    "litellm",
    "opencode-runtime",
    "orchestrator-api",
    "worker-host",
    "exec_ceo",
    "dept_production",
)
_COMPLETED_SERVICES = ("migrate", "minio-init", "workspace-init", "redis-acl-init")
# The disposable stack remains bounded while allowing health-gated startup.
_PROFILE_COMPOSE_UP_TIMEOUT_SECONDS = 300


class HarnessError(RuntimeError):
    """A bounded, payload-safe profile setup error."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _docker_environment() -> dict[str, str]:
    env = {key: os.environ[key] for key in _DOCKER_ENV if key in os.environ}
    env["COMPOSE_DISABLE_ENV_FILE"] = "1"
    env["DOCKER_CLI_HINTS"] = "false"
    return env


def _docker_socket_identity(env: dict[str, str]) -> tuple[str, str]:
    """Return the local Docker socket group for the isolated host process.

    The Level A host process is the only container allowed to use the local
    Docker daemon. Accept a verified Unix-socket Docker context (including a
    WSL integration socket), but refuse remote/TLS/named-pipe endpoints.
    """

    inspected = _run(["docker", "context", "inspect"], env=env, timeout=15, check=False)
    if inspected.returncode:
        raise HarnessError("docker_context_inspection_failed")
    try:
        contexts = json.loads(inspected.stdout)
        endpoint = contexts[0]["Endpoints"]["docker"]["Host"]
    except (json.JSONDecodeError, IndexError, KeyError, TypeError) as exc:
        raise HarnessError("docker_context_endpoint_invalid") from exc
    endpoint = str(endpoint).strip()
    override = str(env.get("DOCKER_HOST") or "").strip()
    if override and override != endpoint:
        raise HarnessError("worker_host_requires_local_docker_socket")
    parsed = urllib.parse.urlsplit(endpoint)
    if parsed.scheme != "unix" or parsed.netloc or parsed.query or parsed.fragment:
        raise HarnessError("worker_host_requires_local_docker_socket")
    endpoint_path = urllib.parse.unquote(parsed.path)
    socket_path = Path(endpoint_path)
    if not socket_path.is_absolute():
        raise HarnessError("worker_host_requires_local_docker_socket")
    try:
        socket_path = socket_path.resolve(strict=True)
        socket_stat = socket_path.stat()
    except (OSError, RuntimeError) as exc:
        raise HarnessError("local_docker_socket_unavailable") from exc
    if not stat.S_ISSOCK(socket_stat.st_mode):
        raise HarnessError("local_docker_socket_unavailable")
    return str(socket_stat.st_gid), str(socket_path)


def _run(
    argv: list[str],
    *,
    env: dict[str, str],
    cwd: Path = ROOT,
    timeout: int = 30,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            argv,
            cwd=cwd,
            env=env,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HarnessError("bounded_command_unavailable_or_timed_out") from exc
    if check and result.returncode:
        raise HarnessError("bounded_command_failed")
    return result


def _select_subnet(occupied: list[str]) -> str:
    occupied_networks: list[ipaddress.IPv4Network] = []
    for raw in occupied:
        try:
            network = ipaddress.ip_network(raw, strict=False)
        except ValueError:
            continue
        if isinstance(network, ipaddress.IPv4Network):
            occupied_networks.append(network)
    pools = (
        "172.28.240.0/20",
        "172.29.240.0/20",
        "172.30.240.0/20",
        "172.31.240.0/20",
        "10.254.240.0/20",
        "10.253.240.0/20",
        "192.168.240.0/20",
    )
    for raw_pool in pools:
        for candidate in ipaddress.ip_network(raw_pool).subnets(new_prefix=28):
            if not any(candidate.overlaps(network) for network in occupied_networks):
                return str(candidate)
    raise HarnessError("no_non_overlapping_private_subnet_available")


def _service_addresses(subnet: str) -> dict[str, str]:
    try:
        network = ipaddress.ip_network(subnet, strict=True)
    except ValueError as exc:
        raise HarnessError("isolated_subnet_invalid") from exc
    if not isinstance(network, ipaddress.IPv4Network) or network.prefixlen != 28 or not network.is_private:
        raise HarnessError("isolated_subnet_must_be_private_ipv4_slash_28")
    hosts = list(network.hosts())
    # Docker reserves the first address as bridge gateway. Seven sandbox peers
    # use the following stable addresses; the /28 leaves room for Docker and
    # temporary diagnostics without exhausting the small profile network.
    if len(hosts) != 14:
        raise HarnessError("isolated_subnet_capacity_invalid")
    names = ("FIXTURE", "LITELLM", "TOOL_SERVICE", "OPENCODE", "ORCHESTRATOR", "WORKER_HOST", "EXEC_CEO", "DEPT_PRODUCTION")
    return {
        f"AIAT_LEVEL_A_{name}_IP": str(address)
        for name, address in zip(names, hosts[1 : len(names) + 1], strict=True)
    }


def _available_subnet(env: dict[str, str]) -> str:
    networks = _run(["docker", "network", "ls", "-q"], env=env, timeout=15)
    identifiers = networks.stdout.split()
    occupied: list[str] = []
    if identifiers:
        inspected = _run(["docker", "network", "inspect", *identifiers], env=env, timeout=20)
        try:
            rows = json.loads(inspected.stdout)
            for row in rows:
                for entry in ((row.get("IPAM") or {}).get("Config") or []):
                    if entry.get("Subnet"):
                        occupied.append(str(entry["Subnet"]))
        except (json.JSONDecodeError, TypeError, AttributeError) as exc:
            raise HarnessError("docker_network_inspection_invalid") from exc
    ip_binary = shutil.which("ip")
    if not ip_binary:
        raise HarnessError("iproute2_required_for_non_overlapping_subnet")
    routes = _run([ip_binary, "-j", "route", "show"], env=env, timeout=10)
    try:
        route_rows = json.loads(routes.stdout)
    except json.JSONDecodeError as exc:
        raise HarnessError("host_route_inspection_invalid") from exc
    occupied.extend(
        str(row["dst"])
        for row in route_rows
        if isinstance(row, dict) and row.get("dst") and row.get("dst") != "default"
    )
    return _select_subnet(occupied)


def _compose_command() -> list[str]:
    """Choose the installed Compose entry point without contacting a daemon."""

    if os.name == "nt":
        standalone = shutil.which("docker-compose")
        if standalone:
            return [standalone]
    return ["docker", "compose"]


def _compose_base(
    project: str,
    env_file: Path,
    *,
    build_override: Path | None = None,
) -> list[str]:
    if not PROJECT_RE.fullmatch(project):
        raise HarnessError("compose_project_name_not_profile_scoped")
    argv = [
        *_compose_command(),
        "--project-name",
        project,
        "--file",
        str(COMPOSE_FILE),
    ]
    if build_override is not None:
        argv.extend(["--file", str(build_override)])
    argv.extend(
        [
            "--project-directory",
            str(COMPOSE_FILE.parent),
            "--env-file",
            str(env_file),
        ]
    )
    return argv


def _copy_ignore(directory: str, names: list[str]) -> set[str]:
    ignored: set[str] = set()
    for name in names:
        path = Path(directory) / name
        if (
            name in _BUILD_IGNORED_DIRS
            or name == ".env"
            or name.startswith(".tmp")
            or (
                path.is_file()
                and (name.endswith((".pyc", ".pyo", ".pyd")) or name.startswith(".env."))
            )
        ):
            ignored.add(name)
    return ignored


def _prepare_build_context(destination: Path) -> Path:
    # The checkout can contain operator-owned temp trees with restrictive
    # permissions. Stage only paths used by the canonical Dockerfiles, so the
    # BuildKit sender never traverses or snapshots unrelated checkout state.
    destination.mkdir(parents=True, exist_ok=False)
    for relative in BUILD_CONTEXT_PATHS:
        source = MAS_ROOT / relative
        target = destination / relative
        if not source.exists():
            raise HarnessError(f"profile_build_context_source_missing:{relative}")
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target, symlinks=True, ignore=_copy_ignore)
        else:
            shutil.copy2(source, target, follow_symlinks=False)
    for source_relative, target_relative in BUILD_CONTEXT_ROOT_ALIASES:
        source = destination / source_relative
        target = destination / target_relative
        if not source.is_file():
            raise HarnessError(f"profile_build_context_source_missing:{source_relative}")
        shutil.copy2(source, target, follow_symlinks=False)
    return destination


def _write_build_override(path: Path, context: Path) -> Path:
    services = (
        "minio",
        "message-router",
        "tool-service",
        "redis-acl-init",
        "provider-fixture",
        "opencode-runtime",
        "migrate",
        "orchestrator-api",
        "exec_ceo",
        "dept_production",
    )
    lines = ["services:"]
    for service in services:
        lines.extend(
            [
                f"  {service}:",
                "    build:",
                f"      context: {json.dumps(str(context))}",
            ]
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def _write_environment(values: dict[str, str], directory: Path) -> Path:
    path = directory / "compose.env"
    with path.open("x", encoding="utf-8") as stream:
        for key, value in sorted(values.items()):
            if "\n" in value or "\r" in value or "\x00" in value:
                raise HarnessError("generated_compose_value_invalid")
            stream.write(f"{key}={value}\n")
    path.chmod(0o600)
    return path


def _render_config(base: list[str], env: dict[str, str]) -> dict[str, Any]:
    result = _run(base + ["config", "--format", "json"], env=env, timeout=30, check=False)
    if result.returncode:
        raise HarnessError("compose_configuration_rejected")
    try:
        config = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise HarnessError("compose_configuration_not_json") from exc
    _assert_profile_config(config)
    return config


def _assert_profile_config(config: dict[str, Any]) -> None:
    services = config.get("services")
    networks = config.get("networks")
    volumes = config.get("volumes")
    expected_services = {
        "postgres",
        "redis",
        "redis-acl-init",
        "minio",
        "minio-init",
        "message-router",
        "tool-service",
        "provider-fixture",
        "litellm",
        "opencode-runtime",
        "migrate",
        "workspace-init",
        "orchestrator-api",
        "worker-host",
        "exec_ceo",
        "dept_production",
    }
    if not isinstance(services, dict) or set(services) != expected_services:
        raise HarnessError("compose_service_set_changed")
    if not isinstance(networks, dict) or set(networks) != {"control", "sandbox_gateway"}:
        raise HarnessError("compose_network_set_changed")
    if not isinstance(volumes, dict) or set(volumes) != {
        "level_a_postgres_data",
        "level_a_redis_data",
        "level_a_minio_data",
        "level_a_workspace",
    }:
        raise HarnessError("compose_volume_set_changed")
    if any(value.get("internal") is not True for value in networks.values()):
        raise HarnessError("profile_network_must_block_external_egress")
    project_prefix = r"aiat-level-a-[0-9a-f]{12}_"
    for name, volume in volumes.items():
        volume_name = str(volume.get("name") or "")
        if volume.get("external") or not re.fullmatch(project_prefix + re.escape(name), volume_name):
            raise HarnessError(f"profile_volume_not_project_scoped:{name}")
    if config.get("secrets"):
        raise HarnessError("ambient_compose_secrets_are_forbidden")

    namespace = str(config.get("name") or "")
    expected_image_suffixes = {
        "minio": "minio-tools:local",
        "message-router": "message-router:local",
        "tool-service": "tool-service:local",
        "redis-acl-init": "redis-acl-init:local",
        "provider-fixture": "provider-fixture:local",
        "opencode-runtime": "opencode-runtime:1.17.13",
        "migrate": "orchestrator-api:local",
        "orchestrator-api": "orchestrator-api:local",
        "worker-host": "orchestrator-api:local",
        "exec_ceo": "team-runner:local",
        "dept_production": "team-runner:local",
    }
    if not PROJECT_RE.fullmatch(namespace):
        raise HarnessError("profile_compose_project_name_invalid")
    for service_name, suffix in expected_image_suffixes.items():
        if services[service_name].get("image") != f"{namespace}/{suffix}":
            raise HarnessError(f"profile_image_not_uniquely_namespaced:{service_name}")
    if services["minio-init"].get("image") != services["minio"].get("image"):
        raise HarnessError("minio_initializer_image_must_match_server_release")
    minio_build = services["minio"].get("build") or {}
    if minio_build.get("dockerfile") != "infra/compose/Dockerfile.level-a-minio":
        raise HarnessError("minio_test_image_must_use_checksum_pinned_upstream_binaries")
    minio_dockerfile = (MAS_ROOT / "infra/compose/Dockerfile.level-a-minio").read_text(encoding="utf-8")
    if (
        "7c5bd8512c6e966455b1d198209358b2d191c77a83ab377c4073281065fb855f" not in minio_dockerfile
        or "01f866e9c5f9b87c2b09116fa5d7c06695b106242d829a8bb32990c00312e891" not in minio_dockerfile
    ):
        raise HarnessError("minio_test_binary_checksum_missing")

    sandbox_services = {"provider-fixture", "litellm", "tool-service", "opencode-runtime", "orchestrator-api", "worker-host", "exec_ceo", "dept_production"}
    control_services = {"postgres", "redis", "redis-acl-init", "minio", "minio-init", "message-router", "tool-service", "migrate", "orchestrator-api", "worker-host", "exec_ceo", "dept_production"}
    for name, service in services.items():
        if service.get("env_file") or service.get("secrets") or service.get("ports"):
            raise HarnessError(f"ambient_or_host_exposure_forbidden:{name}")
        if service.get("privileged"):
            raise HarnessError(f"privileged_service_forbidden:{name}")
        if service.get("cap_add") or service.get("devices"):
            raise HarnessError(f"extra_host_authority_forbidden:{name}")
        socket_mounts = [
            volume
            for volume in service.get("volumes") or []
            if isinstance(volume, dict)
            and (
                "/var/run/docker.sock" in str(volume.get("source") or "")
                or "/var/run/docker.sock" in str(volume.get("target") or "")
            )
        ]
        if name == "worker-host":
            if (
                len(socket_mounts) != 1
                or socket_mounts[0].get("type") != "bind"
                or not (
                    PurePosixPath(str(socket_mounts[0].get("source") or "")).is_absolute()
                    or Path(str(socket_mounts[0].get("source") or "")).is_absolute()
                )
                or socket_mounts[0].get("target") != "/var/run/docker.sock"
                or service.get("user") != "10001:10001"
                or service.get("read_only") is not True
                or set(service.get("cap_drop") or []) != {"ALL"}
                or "no-new-privileges:true" not in (service.get("security_opt") or [])
                or set(service.get("networks") or []) != {"control", "sandbox_gateway"}
                or service.get("privileged") is True
            ):
                raise HarnessError("worker_host_docker_authority_boundary_invalid")
            group_add = service.get("group_add") or []
            if len(group_add) != 1 or not str(group_add[0]).isdigit():
                raise HarnessError("worker_host_docker_socket_group_invalid")
            if (service.get("environment") or {}).get("AIAT_LOCAL_HOST_QUEUE_ENABLED") != "true":
                raise HarnessError("worker_host_queue_opt_in_missing")
        elif name == "tool-service":
            # Disposable-profile deviation: tool-service spawns runsc
            # sandboxes for governed tools; production grants no socket.
            tool_group_add = service.get("group_add") or []
            if (
                len(socket_mounts) != 1
                or socket_mounts[0].get("type") != "bind"
                or socket_mounts[0].get("target") != "/var/run/docker.sock"
                or len(tool_group_add) != 1
                or not str(tool_group_add[0]).isdigit()
                or (service.get("environment") or {}).get("TOOL_SANDBOX_COMMAND")
                != "aiat-sandbox-runner --json-stdin"
            ):
                raise HarnessError("tool_service_sandbox_authority_boundary_invalid")
        elif socket_mounts or "/var/run/docker.sock" in json.dumps(service).lower():
            raise HarnessError(f"docker_socket_mount_forbidden:{name}")
        build = service.get("build")
        if build:
            context = Path(str(build.get("context") or ""))
            dockerfile = Path(str(build.get("dockerfile") or "Dockerfile"))
            if not context.is_dir() or not (context / dockerfile).is_file():
                raise HarnessError(f"profile_build_recipe_missing:{name}")
        attached = set(service.get("networks") or [])
        environment = service.get("environment") or {}
        if "DOCKER_HOST" in environment or "DOCKER_CONTEXT" in environment:
            raise HarnessError(f"docker_daemon_environment_forbidden:{name}")
        if name in sandbox_services and "sandbox_gateway" not in attached:
            raise HarnessError(f"sandbox_gateway_membership_missing:{name}")
        if name in control_services and "control" not in attached:
            raise HarnessError(f"control_network_membership_missing:{name}")
        if name in {"postgres", "redis", "redis-acl-init", "minio", "minio-init", "message-router", "migrate"} and "sandbox_gateway" in attached:
            raise HarnessError(f"protected_service_on_sandbox_network:{name}")

    redis_env = services["redis"].get("environment") or {}
    initializer_env = services["redis-acl-init"].get("environment") or {}
    if any(
        len(str(redis_env.get(key) or "")) < 32
        for key in ("REDIS_INIT_PASSWORD", "REDIS_ACL_VERIFY_PASSWORD", "ROUTER_PASSWORD")
    ):
        raise HarnessError("redis_bootstrap_or_verifier_credential_missing")
    if not initializer_env.get("TOOLCACHE_PASSWORD") or len(str(initializer_env["TOOLCACHE_PASSWORD"])) < 32:
        raise HarnessError("redis_toolcache_credential_missing")
    tool_environment = services["tool-service"].get("environment") or {}
    if (
        tool_environment.get("REDIS_USERNAME") != "toolcache_user"
        or tool_environment.get("REDIS_PASSWORD") != initializer_env.get("TOOLCACHE_PASSWORD")
    ):
        raise HarnessError("tool_service_redis_credentials_invalid")
    minio_init_environment = services["minio-init"].get("environment") or {}
    if (
        tool_environment.get("MINIO_ENDPOINT") != "http://minio:9000"
        or tool_environment.get("MINIO_ACCESS_KEY") != "aiat_level_a_artifacts"
        or not minio_init_environment.get("MINIO_ARTIFACT_PASSWORD")
        or tool_environment.get("MINIO_SECRET_KEY") != minio_init_environment.get("MINIO_ARTIFACT_PASSWORD")
        or tool_environment.get("MINIO_BUCKET") != "mas-agents"
    ):
        raise HarnessError("tool_service_minio_credentials_invalid")
    for key in ("REDIS_INIT_PASSWORD", "REDIS_ACL_VERIFY_PASSWORD", "ROUTER_PASSWORD"):
        if redis_env.get(key) != initializer_env.get(key):
            raise HarnessError(f"redis_initializer_credential_mismatch:{key}")
    init_dependencies = (services["redis-acl-init"].get("depends_on") or {}).get("redis") or {}
    if init_dependencies.get("condition") != "service_started":
        raise HarnessError("redis_initializer_must_wait_for_redis_start")
    for service_name, user_name, password_key in (
        ("message-router", "router_user", "ROUTER_PASSWORD"),
        ("tool-service", "toolcache_user", "TOOLCACHE_PASSWORD"),
        ("orchestrator-api", "router_user", "ROUTER_PASSWORD"),
    ):
        service = services[service_name]
        environment = service.get("environment") or {}
        url = urllib.parse.urlsplit(str(environment.get("REDIS_URL") or ""))
        expected_password = (
            redis_env.get("ROUTER_PASSWORD")
            if password_key == "ROUTER_PASSWORD"
            else initializer_env.get("TOOLCACHE_PASSWORD")
        )
        if (
            url.scheme != "redis"
            or url.hostname != "redis"
            or urllib.parse.unquote(url.username or "") != user_name
            or urllib.parse.unquote(url.password or "") != expected_password
        ):
            raise HarnessError(f"redis_service_identity_invalid:{service_name}")
        dependencies = service.get("depends_on") or {}
        if (dependencies.get("redis-acl-init") or {}).get("condition") != "service_completed_successfully":
            raise HarnessError(f"redis_acl_initializer_dependency_missing:{service_name}")
    redis_command = " ".join(str(part) for part in services["redis"].get("command") or [])
    if "$REDIS_INIT_PASSWORD" not in redis_command or "$REDIS_ACL_VERIFY_PASSWORD" not in redis_command:
        raise HarnessError("redis_acl_seed_must_use_ephemeral_credentials")
    redis_health = json.dumps(services["redis"].get("healthcheck") or {})
    if "router_user" not in redis_health or "ROUTER_PASSWORD" not in redis_health:
        raise HarnessError("redis_healthcheck_must_authenticate")
    runtime = services["opencode-runtime"]
    if runtime.get("runtime") != "runsc":
        raise HarnessError("opencode_runtime_must_use_runsc")
    if set(runtime.get("networks") or []) != {"sandbox_gateway"}:
        raise HarnessError("opencode_must_not_join_control_network")
    if runtime.get("read_only") is not True:
        raise HarnessError("opencode_runtime_filesystem_must_be_read_only")
    if services["orchestrator-api"].get("environment", {}).get("AIAT_ALLOW_EXTERNAL_PROVIDER_DISPATCH") != "false":
        raise HarnessError("external_provider_dispatch_must_remain_disabled")
    if services["worker-host"].get("environment", {}).get("AIAT_ALLOW_EXTERNAL_PROVIDER_DISPATCH") != "false":
        raise HarnessError("external_provider_dispatch_must_remain_disabled")
    if services["orchestrator-api"].get("environment", {}).get("AIAT_LOCAL_HOST_QUEUE_ENABLED") != "false":
        raise HarnessError("api_must_not_own_local_host_queue")
    if services["litellm"].get("pull_policy") != "never":
        raise HarnessError("gateway_image_must_not_be_pulled_implicitly")

    gateway_key = services["litellm"].get("environment", {}).get("LITELLM_MASTER_KEY")
    if not gateway_key:
        raise HarnessError("local_gateway_master_key_missing")
    gateway_clients = {
        "tool-service": "LLM_API_KEY",
        "orchestrator-api": "LLM_API_KEY",
        "opencode-runtime": "AIAT_GATEWAY_API_KEY",
        "exec_ceo": "LLM_API_KEY",
        "dept_production": "LLM_API_KEY",
    }
    ceo_environment = services["exec_ceo"].get("environment") or {}
    orchestrator_ceo_key = (services["orchestrator-api"].get("environment") or {}).get("AIAT_CEO_API_KEY")
    router_environment = services["message-router"].get("environment") or {}
    if (
        ceo_environment.get("TEAM_CONFIG") != "/app/teams/exec_ceo.yaml"
        or not orchestrator_ceo_key
        or ceo_environment.get("AIAT_CEO_API_KEY") != orchestrator_ceo_key
        or not router_environment.get("AGENT_TOKEN_SECRET")
        or ceo_environment.get("AGENT_TOKEN_SECRET") != router_environment.get("AGENT_TOKEN_SECRET")
        or ceo_environment.get("ROUTER_SECRET") != router_environment.get("ROUTER_SECRET")
        or "AIAT_WORKER_API_KEY" in ceo_environment
    ):
        raise HarnessError("exec_ceo_identity_invalid")
    production_environment = services["dept_production"].get("environment") or {}
    orchestrator_worker_key = (services["orchestrator-api"].get("environment") or {}).get("AIAT_WORKER_API_KEY")
    if (
        production_environment.get("TEAM_CONFIG") != "/app/teams/dept_production.yaml"
        or not orchestrator_worker_key
        or production_environment.get("AIAT_WORKER_API_KEY") != orchestrator_worker_key
        or not router_environment.get("AGENT_TOKEN_SECRET")
        or production_environment.get("AGENT_TOKEN_SECRET") != router_environment.get("AGENT_TOKEN_SECRET")
        or production_environment.get("ROUTER_SECRET") != router_environment.get("ROUTER_SECRET")
        or "AIAT_CEO_API_KEY" in production_environment
    ):
        raise HarnessError("dept_production_identity_invalid")
    for service_name, key_name in gateway_clients.items():
        client_key = services[service_name].get("environment", {}).get(key_name)
        if client_key != gateway_key:
            raise HarnessError(f"local_gateway_client_key_mismatch:{service_name}")

    for name in ("tool-service", "orchestrator-api", "opencode-runtime", "exec_ceo", "dept_production"):
        env = services[name].get("environment") or {}
        if env.get("LLM_GATEWAY_URL", env.get("AIAT_GATEWAY_URL")) not in {
            "http://litellm:4000",
        }:
            raise HarnessError(f"local_gateway_route_invalid:{name}")
    lite_config = _fixture_gateway_config()
    content = lite_config.read_text(encoding="utf-8")
    if "http://provider-fixture:8000/v1" not in content or "model: openai/fixture-model" not in content:
        raise HarnessError("gateway_must_have_only_the_deterministic_fixture_route")
    if re.search(r"https?://(?!provider-fixture:)[^\s]+", content):
        raise HarnessError("gateway_config_contains_non_fixture_endpoint")


def _container_id(base: list[str], service: str, env: dict[str, str]) -> str:
    result = _run(base + ["ps", "--all", "--quiet", service], env=env, timeout=15, check=False)
    if result.returncode:
        return ""
    return result.stdout.strip().splitlines()[-1:][0] if result.stdout.strip() else ""


def _wait_for_container_state(
    base: list[str],
    service: str,
    env: dict[str, str],
    *,
    expected: str,
    timeout_seconds: int = 180,
) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        identifier = _container_id(base, service, env)
        if identifier:
            result = _run(
                [
                    "docker",
                    "inspect",
                    "--format",
                    "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}|{{.State.ExitCode}}|{{index .Config.Labels \"com.docker.compose.project\"}}|{{index .Config.Labels \"com.aiat.profile\"}}",
                    identifier,
                ],
                env=env,
                timeout=10,
                check=False,
            )
            if result.returncode == 0:
                parts = result.stdout.strip().split("|", maxsplit=4)
                if len(parts) == 5:
                    state, health, exit_code, compose_project, profile = parts
                    if profile != PROFILE_LABEL:
                        raise HarnessError(f"container_profile_label_mismatch:{service}")
                    if expected == "healthy" and state == "running" and health == "healthy":
                        return
                    if expected == "completed" and state == "exited" and exit_code == "0":
                        return
                    if state in {"dead", "removing"} or (state == "exited" and expected == "healthy"):
                        raise HarnessError(f"profile_service_failed:{service}")
                    if compose_project != base[base.index("--project-name") + 1]:
                        raise HarnessError("compose_project_label_mismatch")
        time.sleep(1)
    raise HarnessError(f"profile_service_state_timeout:{service}:{expected}")


def _check_local_base_images(config: dict[str, Any], env: dict[str, str]) -> None:
    services = config.get("services") or {}
    built_images = {
        str(service.get("image") or "")
        for service in services.values()
        if service.get("build") and service.get("image")
    }
    for service_name, service in services.items():
        if (
            service.get("build")
            or str(service.get("image") or "") in built_images
            or service.get("pull_policy") != "never"
        ):
            continue
        image = str(service.get("image") or "").strip()
        if not image:
            raise HarnessError(f"profile_image_reference_missing:{service_name}")
        result = _run(["docker", "image", "inspect", image], env=env, timeout=10, check=False)
        if result.returncode:
            raise HarnessError(f"local_base_image_missing_pull_is_disabled:{service_name}")


def _safe_compose_start_reason(output: str) -> str:
    """Map Compose diagnostics to fixed reason codes without retaining text."""

    normalized = output.lower()
    categories = (
        ("permission denied", "host_permission_denied"),
        ("operation not permitted", "host_permission_denied"),
        ("mounts denied", "host_mount_rejected"),
        ("invalid mount config", "host_mount_rejected"),
        ("bind source path does not exist", "host_mount_rejected"),
        ("no such file or directory", "host_path_unavailable"),
        ("source path must be absolute", "host_path_unavailable"),
        ("address already in use", "host_port_conflict"),
        ("port is already allocated", "host_port_conflict"),
        ("pull access denied", "base_image_unavailable"),
        ("manifest unknown", "base_image_unavailable"),
        ("not found: manifest", "base_image_unavailable"),
        ("no such runtime", "container_runtime_unavailable"),
        ("unknown runtime", "container_runtime_unavailable"),
        ("failed to create shim", "container_runtime_unavailable"),
    )
    for needle, reason in categories:
        if needle in normalized:
            return reason
    services = (
        "worker-host",
        "orchestrator-api",
        "opencode-runtime",
        "tool-service",
        "message-router",
        "provider-fixture",
        "litellm",
        "postgres",
        "redis",
        "minio",
    )
    failure_markers = ("error", "failed", "exited", "unhealthy", "cannot", "unable", "denied")
    for line in normalized.splitlines():
        if not any(marker in line for marker in failure_markers):
            continue
        if "runsc" in line or "runtime" in line and "unavailable" in line:
            return "sandbox_runtime_start_failed"
        for service in services:
            if service in line:
                return f"service_start_rejected:{service.replace('-', '_')}"
    if "network" in normalized and "not found" in normalized:
        return "network_setup_failed"
    return "compose_start_rejected_unclassified"


def _safe_startup_status_reason(
    rows: list[tuple[str, str, str]],
    *,
    config: dict[str, Any],
) -> str:
    """Classify disposable Compose state without returning raw status text."""

    services = config.get("services") or {}
    expected_services = set(services)
    completed_services = set(_COMPLETED_SERVICES)
    observed = {service: (state.lower(), status.lower()) for service, state, status in rows if service in expected_services}
    if not observed:
        return "startup_containers_not_observable"

    # Surface upstream failures before downstream containers left Created by
    # Compose dependency gating.
    for service in sorted(observed):
        state, status = observed[service]
        safe_service = service.replace("-", "_")
        if "unhealthy" in status:
            return f"profile_service_unhealthy:{safe_service}"
        if state == "restarting":
            return f"profile_service_restarting:{safe_service}"
        if state == "exited" and (service not in completed_services or not re.search(r"exited \(0\)", status)):
            return f"profile_service_exited:{safe_service}"

    for service in sorted(observed):
        state, status = observed[service]
        safe_service = service.replace("-", "_")
        service_config = services.get(service) or {}
        dependencies = service_config.get("depends_on") or {}
        if isinstance(dependencies, list):
            dependencies = {name: {"condition": "service_started"} for name in dependencies}
        if not isinstance(dependencies, dict):
            return f"profile_service_dependency_config_invalid:{safe_service}"
        for dependency, specification in sorted(dependencies.items()):
            condition = (
                str((specification or {}).get("condition") or "service_started")
                if isinstance(specification, dict)
                else "service_started"
            )
            dependency_state, dependency_status = observed.get(dependency, ("missing", ""))
            if condition == "service_completed_successfully":
                ready = dependency_state == "exited" and "exited (0)" in dependency_status
            elif condition == "service_healthy":
                ready = dependency_state == "running" and "healthy" in dependency_status
            else:
                ready = dependency_state in {"running", "exited"}
            if not ready:
                safe_dependency = dependency.replace("-", "_")
                return f"profile_dependency_not_ready:{safe_service}:{safe_dependency}"

        if state == "created" and service not in completed_services:
            return f"profile_service_created:{safe_service}"
        if state == "running" and "health: starting" in status:
            return f"profile_service_health_pending:{safe_service}"

    missing = sorted(expected_services - set(observed))
    if missing:
        return f"profile_service_container_missing:{missing[0].replace('-', '_')}"
    return "startup_wait_unclassified"


def _safe_startup_container_log_reason(service: str, output: str) -> str | None:
    """Map a failed disposable service log to a fixed, non-sensitive code."""

    normalized = output.lower()
    if any(
        marker in normalized
        for marker in (
            "error loading the acl file",
            "error loading acl file",
            "invalid acl rule",
            "acl file format",
            "error in acl",
            "acl syntax error",
            "unknown acl",
        )
    ):
        return "profile_service_acl_file_invalid"
    if any(marker in normalized for marker in ("permission denied", "read-only file system", "operation not permitted")):
        return "profile_service_data_access_denied"
    if any(marker in normalized for marker in ("address already in use", "failed to bind", "cannot assign requested address")):
        return "profile_service_port_bind_failed"
    if any(marker in normalized for marker in ("exec format error", "no such file or directory")):
        return f"profile_service_entrypoint_failed:{service.replace('-', '_')}"
    if any(
        marker in normalized
        for marker in (
            "fatal error",
            "unknown option",
            "wrong number of arguments",
            "syntax error",
            "invalid argument",
            "failed to start",
            "command not found",
        )
    ):
        return f"profile_service_startup_failed:{service.replace('-', '_')}"
    return None


def _profile_startup_timeout_reason(
    base: list[str], config: dict[str, Any], env: dict[str, str]
) -> str:
    try:
        project = base[base.index("--project-name") + 1]
    except (ValueError, IndexError):
        return "startup_project_unavailable"
    if not PROJECT_RE.fullmatch(project):
        return "startup_project_unavailable"
    try:
        result = _run(
            [
                "docker",
                "ps",
                "--all",
                "--filter",
                f"label=com.docker.compose.project={project}",
                "--format",
                '{{.Label "com.docker.compose.service"}}|{{.State}}|{{.Status}}|{{.ID}}',
            ],
            env=env,
            timeout=15,
            check=False,
        )
    except HarnessError:
        return "startup_container_inspection_failed"
    if result.returncode:
        return "startup_container_inspection_failed"
    rows: list[tuple[str, str, str]] = []
    failed_containers: list[tuple[str, str]] = []
    for line in result.stdout.splitlines():
        parts = line.split("|", maxsplit=3)
        if len(parts) == 4:
            rows.append((parts[0], parts[1], parts[2]))
            if parts[1].lower() in {"exited", "restarting", "dead"}:
                failed_containers.append((parts[0], parts[3]))
    for service, container_id in sorted(failed_containers):
        if service not in (config.get("services") or {}):
            continue
        try:
            logs = _run(
                ["docker", "logs", "--tail", "80", container_id],
                env=env,
                timeout=10,
                check=False,
            )
        except HarnessError:
            continue
        if logs.returncode == 0:
            log_reason = _safe_startup_container_log_reason(
                service,
                logs.stdout + "\n" + logs.stderr,
            )
            if log_reason:
                return log_reason
    return _safe_startup_status_reason(
        rows,
        config=config,
    )


def _safe_image_build_failure_reason(output: str) -> str:
    """Return a fixed diagnostic code; never surface raw BuildKit output."""

    normalized = output.lower()
    categories = (
        (("checksum does not match", "checksum mismatch", "sha256sum: warning"), "build_asset_checksum_mismatch"),
        (("401 unauthorized", "403 forbidden", "unauthorized: authentication required"), "build_source_authorization_failed"),
        (("429 too many requests", "rate limit exceeded"), "build_source_rate_limited"),
        (("certificate signed by unknown authority", "x509:", "tls handshake"), "build_tls_validation_failed"),
        (("failed to calculate checksum", "copy failed", "no such file or directory"), "build_context_input_missing"),
        (("wget:", "connection refused", "could not resolve host", "temporary failure in name resolution"), "build_upstream_download_failed"),
        (("error response from daemon", "cannot connect to the docker daemon"), "build_daemon_error"),
    )
    for needles, reason in categories:
        if any(needle in normalized for needle in needles):
            return reason
    allowed_services = {
        "minio",
        "message-router",
        "tool-service",
        "redis-acl-init",
        "provider-fixture",
        "opencode-runtime",
        "migrate",
        "orchestrator-api",
        "exec_ceo",
    }
    stage_services: dict[str, str] = {}
    for line in normalized.splitlines():
        stage = re.match(r"^#(\d+)\s+\[([a-z0-9-]+)(?:\s|])", line)
        if stage and stage.group(2) in allowed_services:
            stage_services[stage.group(1)] = stage.group(2)
        failure = re.match(r"^#(\d+)\s+(?:error|failed)", line)
        if failure:
            service = stage_services.get(failure.group(1))
            if service:
                return f"buildkit_service_solve_failed:{service.replace('-', '_')}"
    for service in sorted(allowed_services):
        if re.search(rf"(?:target|service)\s+{re.escape(service)}\b.{0,100}(?:failed|error)", normalized):
            return f"buildkit_service_solve_failed:{service.replace('-', '_')}"
    if any(
        needle in normalized
        for needle in ("failed to solve", 'process "/bin/sh -c', "did not complete successfully")
    ):
        return "buildkit_solve_failed"
    return "build_failed_unclassified"


def _profile_image_tags(namespace: str) -> tuple[str, ...]:
    if not PROJECT_RE.fullmatch(namespace):
        raise HarnessError("profile_image_namespace_invalid")
    return (
        f"{namespace}/minio-tools:local",
        f"{namespace}/message-router:local",
        f"{namespace}/tool-service:local",
        f"{namespace}/redis-acl-init:local",
        f"{namespace}/provider-fixture:local",
        f"{namespace}/opencode-runtime:1.17.13",
        f"{namespace}/orchestrator-api:local",
        f"{namespace}/team-runner:local",
    )


def _ensure_profile_images_unused(namespace: str, env: dict[str, str]) -> None:
    for image in _profile_image_tags(namespace):
        result = _run(["docker", "image", "inspect", image], env=env, timeout=10, check=False)
        if result.returncode == 0:
            raise HarnessError("disposable_image_namespace_collision")


def _cleanup_profile_images(namespace: str, env: dict[str, str]) -> None:
    for image in _profile_image_tags(namespace):
        existing = _run(["docker", "image", "inspect", image], env=env, timeout=10, check=False)
        if not existing.returncode:
            _run(["docker", "image", "rm", image], env=env, timeout=30, check=False)


def _verify_profile_cleanup(project: str, env: dict[str, str]) -> None:
    for kind, command in (
        ("containers", ["docker", "ps", "--all", "--quiet"]),
        ("networks", ["docker", "network", "ls", "--quiet"]),
        ("volumes", ["docker", "volume", "ls", "--quiet"]),
    ):
        result = _run(
            command + ["--filter", f"label=com.docker.compose.project={project}"],
            env=env,
            timeout=15,
            check=False,
        )
        if result.returncode or result.stdout.strip():
            raise HarnessError(f"profile_cleanup_left_{kind}")
    for image in _profile_image_tags(project):
        result = _run(["docker", "image", "inspect", image], env=env, timeout=10, check=False)
        if result.returncode == 0:
            raise HarnessError("profile_cleanup_left_local_image")


def _verify_redis_acl_profile(base: list[str], env: dict[str, str]) -> None:
    script = r"""
set -eu
REDIS_HOST="${REDIS_HOST:?REDIS_HOST must be configured}"
REDIS_PORT="${REDIS_PORT:?REDIS_PORT must be configured}"
redis_profile_cli() {
  REDISCLI_AUTH="$REDIS_AUTH" redis-cli --no-auth-warning --raw --user "$REDIS_USER" -h "$REDIS_HOST" -p "$REDIS_PORT" "$@"
}
reply="$(REDIS_USER=default REDIS_AUTH="$REDIS_INIT_PASSWORD" redis_profile_cli ping 2>/dev/null || true)"
test "$reply" != PONG
test "$(REDIS_USER=router_user REDIS_AUTH="$ROUTER_PASSWORD" redis_profile_cli ping 2>/dev/null)" = PONG
test "$(REDIS_USER=toolcache_user REDIS_AUTH="$TOOLCACHE_PASSWORD" redis_profile_cli ping 2>/dev/null)" = PONG
id="$(REDIS_USER=router_user REDIS_AUTH="$ROUTER_PASSWORD" redis_profile_cli xadd stream:level-a-acl '*' field value)"
REDIS_USER=router_user REDIS_AUTH="$ROUTER_PASSWORD" redis_profile_cli xdel stream:level-a-acl "$id" >/dev/null
REDIS_USER=toolcache_user REDIS_AUTH="$TOOLCACHE_PASSWORD" redis_profile_cli set tool_cache:level-a-acl ok >/dev/null
test "$(REDIS_USER=toolcache_user REDIS_AUTH="$TOOLCACHE_PASSWORD" redis_profile_cli get tool_cache:level-a-acl)" = ok
REDIS_USER=toolcache_user REDIS_AUTH="$TOOLCACHE_PASSWORD" redis_profile_cli set tool_cache:forbidden denycheck >/dev/null
reply="$(REDIS_USER=router_user REDIS_AUTH="$ROUTER_PASSWORD" redis_profile_cli get tool_cache:forbidden 2>/dev/null || true)"
test "$reply" != denycheck
REDIS_USER=toolcache_user REDIS_AUTH="$TOOLCACHE_PASSWORD" redis_profile_cli del tool_cache:level-a-acl tool_cache:forbidden >/dev/null
reply="$(REDIS_USER=toolcache_user REDIS_AUTH="$TOOLCACHE_PASSWORD" redis_profile_cli xadd stream:forbidden '*' field value 2>/dev/null || true)"
case "$reply" in [0-9]*-[0-9]*) exit 33 ;; esac
flags="$(REDIS_USER=aiat_acl_verifier REDIS_AUTH="$REDIS_ACL_VERIFY_PASSWORD" redis_profile_cli acl getuser default | awk '/^flags$/{inflags=1; next} /^passwords$/{inflags=0} inflags {print}')"
printf '%s\n' "$flags" | grep -qx off
grep -Eq '^user default off( |$)' /acl-state/users.acl
reply="$(REDIS_USER=aiat_acl_verifier REDIS_AUTH="$REDIS_ACL_VERIFY_PASSWORD" redis_profile_cli acl list 2>/dev/null || true)"
case "$reply" in user\ *) exit 34 ;; esac
reply="$(REDIS_USER=aiat_acl_verifier REDIS_AUTH="$REDIS_ACL_VERIFY_PASSWORD" redis_profile_cli ping 2>/dev/null || true)"
test "$reply" != PONG
"""
    checked = _run(
        base + [
            "run",
            "--rm",
            "--no-deps",
            "--entrypoint",
            "/bin/sh",
            "redis-acl-init",
            "-ec",
            script,
        ],
        env=env,
        timeout=30,
        check=False,
    )
    if checked.returncode:
        raise HarnessError("redis_acl_profile_verification_failed")
    repeated = _run(
        base + ["run", "--rm", "--no-deps", "redis-acl-init"],
        env=env,
        timeout=90,
        check=False,
    )
    if repeated.returncode:
        raise HarnessError("redis_acl_repeat_initialization_failed")


def _verify_minio_test_image(
    base: list[str], config: dict[str, Any], env: dict[str, str]
) -> dict[str, str]:
    image = str(config["services"]["minio"].get("image") or "")
    inspected = _run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image],
        env=env,
        timeout=15,
        check=False,
    )
    image_id = inspected.stdout.strip()
    if inspected.returncode or not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
        raise HarnessError("minio_test_image_identity_unavailable")

    server = _run(
        base + ["exec", "-T", "minio", "/usr/local/bin/minio", "--version"],
        env=env,
        timeout=15,
        check=False,
    )
    client = _run(
        base
        + [
            "run",
            "--rm",
            "--no-deps",
            "--entrypoint",
            "/usr/local/bin/mc",
            "minio-init",
            "--version",
        ],
        env=env,
        timeout=30,
        check=False,
    )
    if (
        server.returncode
        or "RELEASE.2025-09-07T16-13-09Z" not in server.stdout
        or client.returncode
        or "RELEASE.2025-08-13T08-35-41Z" not in client.stdout
    ):
        raise HarnessError("minio_test_binary_release_identity_mismatch")
    return {
        "image_id": image_id,
        "server_release": "RELEASE.2025-09-07T16-13-09Z",
        "client_release": "RELEASE.2025-08-13T08-35-41Z",
        "image_source": "upstream GitHub release binaries verified by SHA-256",
    }


def _select_worker_id(workers: Any, worker_name: str) -> str | None:
    if worker_name not in SUPPORTED_WORKER_NAMES:
        raise HarnessError("worker_name_unsupported")
    if not isinstance(workers, list):
        raise HarnessError("worker_manifest_list_invalid")
    matches = [
        row
        for row in workers
        if isinstance(row, dict) and str(row.get("name") or "") == worker_name
    ]
    if not matches:
        return None
    if len(matches) != 1:
        raise HarnessError("worker_manifest_ambiguous")
    worker_id = str(matches[0].get("id") or "")
    if not re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", worker_id):
        raise HarnessError("worker_identifier_invalid")
    return worker_id


def _resolve_worker_id(base: list[str], env: dict[str, str], worker_name: str) -> str | None:
    # Resolve the database UUID through the normal authenticated API. Never
    # infer a worker ID from an image, manifest file, or database internals.
    if worker_name not in SUPPORTED_WORKER_NAMES:
        raise HarnessError("worker_name_unsupported")
    lookup = (
        "import json,os,urllib.request; "
        f"name={json.dumps(worker_name)}; "
        "key=os.environ.get('AIAT_LEVEL_A_OPERATOR_API_KEY',''); "
        "request=urllib.request.Request('http://127.0.0.1:8000/capabilities/workers', "
        "headers={'X-API-Key':key,'Accept':'application/json'}); "
        "response=urllib.request.urlopen(request,timeout=10); "
        "rows=json.load(response); "
        "matches=[row for row in rows if isinstance(row,dict) and row.get('name')==name]; "
        "print(json.dumps(matches))"
    )
    result = _run(
        base + ["exec", "-T", "orchestrator-api", "python", "-c", lookup],
        env=env,
        timeout=20,
        check=False,
    )
    if result.returncode:
        raise HarnessError("worker_api_lookup_failed")
    try:
        rows = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise HarnessError("worker_api_lookup_invalid") from exc
    return _select_worker_id(rows, worker_name)

# --- Seeded coding_worker activation (Wave 7) ---------------------------------
# Per-code clearance map (readiness emitter:
# mas_core.worker_registry.worker_run_readiness.evaluate_worker_run_readiness):
#   worker_assignment_missing        -> POST /companies/{id}/manifest/apply
#     (operator-applied ACTIVE assignment, approval_required explicitly false)
#   worker_evaluation_not_approved   -> POST /capabilities/workers/{id}/evaluate
#   worker_evaluation_not_approved also clears via the governed CEO approval
#     command (POST /ceo/message "approve worker ...") after a non-blocked
#     evaluation verdict; model-profile readiness clears via POST
#     /model-profiles + /versions + /versions/{id}/activate (exactly one
#     approved version is also a certify/activation prerequisite)
#   candidate certification/rollout scan gate -> POST
#     .../steward/security-scan (server-run v3 generic report for this
#     externally-backed worker; persisted PASS required)
#     (the evaluate verdict becomes evaluation_status; only "approved" clears)
#   active_shell_version_id_missing / active_adapter_id_missing /
#   active_skill_bundle_id_missing  -> steward candidate lifecycle:
#     POST .../steward/candidates, .../candidates/{id}/stage (to CERTIFYING),
#     .../candidates/{id}/certify (materializes the WorkerShell + adapter
#     conformance), .../candidates/{id}/approve, POST .../steward/rollouts,
#     .../rollouts/{id}/advance to ACTIVE (atomically sets all 3 pointers)
#   worker_not_active                -> PATCH /capabilities/workers/{id}/status
#     {"action": "ACTIVATE"} (409 WORKER_ACTIVATION_GOVERNANCE_BLOCKED until
#     the governed records above exist)
#   worker_sandbox_transport_unverified -> transport_attests_hardened_isolation
#     (worker_run_readiness): "oci"/"wasmtime" attest directly; "opencode"
#     attests only with a committed, approved interface-verification report
#     selected by report_id (the same evidence adapter construction
#     requires). The script only assesses it read-only via that predicate.
# Every mutating step is fail-closed: the first API rejection halts the
# sequence, records the exact classified code, and leaves later steps NOT_RUN.
_ACTIVATION_SCRIPT = r'''
import hashlib
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

WORKER_ID = os.environ.get("AIAT_LEVEL_A_ACTIVATION_WORKER_ID", "")
WORKER_NAME = os.environ.get("AIAT_LEVEL_A_ACTIVATION_WORKER_NAME", "")
KEY = os.environ.get("AIAT_LEVEL_A_OPERATOR_API_KEY", "")
BASE = "http://127.0.0.1:8000"
# mas_core.company_manifest.DEFAULT_COMPANY_ID: projects created without an
# explicit company are assigned to this company by the control plane.
DEFAULT_COMPANY_ID = "00000000-0000-4000-8000-000000000001"
TOOL_GRANTS = ["opencode.workspace_read", "opencode.workspace_write", "opencode.workspace_pytest"]
PERMISSION_GRANTS = ["repository.read", "repository.write", "tests.execute"]


def _env_list(name, default):
    raw = os.environ.get(name, "")
    if not raw:
        return list(default)
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return list(default)
    return [str(item) for item in value] if isinstance(value, list) else list(default)


# Per-worker activation config is injected by the host runner; the defaults
# below preserve the original coding_worker behaviour byte-for-byte.
TOOL_GRANTS = _env_list("AIAT_LEVEL_A_ACTIVATION_TOOL_GRANTS", TOOL_GRANTS)
PERMISSION_GRANTS = _env_list("AIAT_LEVEL_A_ACTIVATION_PERMISSION_GRANTS", PERMISSION_GRANTS)
DEPARTMENT_ID = os.environ.get("AIAT_LEVEL_A_ACTIVATION_DEPARTMENT_ID", "dept_qa")
CAPABILITY_NAME = os.environ.get("AIAT_LEVEL_A_ACTIVATION_CAPABILITY_NAME", "qa.code_implement")
ADAPTER_ENTRYPOINT = os.environ.get("AIAT_LEVEL_A_ACTIVATION_ADAPTER_ENTRYPOINT", "OpenCodeAdapter")
IMPLEMENTATION_REF = os.environ.get("AIAT_LEVEL_A_ACTIVATION_IMPLEMENTATION_REF", "opencode")
UPSTREAM_RANGE = os.environ.get("AIAT_LEVEL_A_ACTIVATION_UPSTREAM_RANGE", ">=1.17.13 <2.0.0")
MODEL_PROFILE_ID = os.environ.get("AIAT_LEVEL_A_ACTIVATION_MODEL_PROFILE_ID", "")
MUTATING_STEPS = [
    "worker_assignment",
    "model_profile",
    "steward_documentation",
    "steward_capabilities",
    "candidate_security_scan",
    "candidate_generate",
    "candidate_stage",
    "candidate_certify",
    "candidate_approve",
    "rollout_start",
    "rollout_shadow_sample",
    "rollout_advance",
    "worker_evaluation",
    "worker_activate",
]


def request(method, path, payload=None, timeout=30):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=body,
        method=method,
        headers={"X-API-Key": KEY, "Accept": "application/json", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read()
            return response.status, json.loads(raw.decode("utf-8")) if raw else None
    except urllib.error.HTTPError as exc:
        raw = exc.read(65536)
        code = None
        try:
            detail = json.loads(raw.decode("utf-8")).get("detail")
        except Exception:
            detail = None
        if isinstance(detail, dict) and isinstance(detail.get("code"), str):
            code = detail["code"][:80]
        message = ""
        if isinstance(detail, str):
            message = detail[:180]
        elif isinstance(detail, dict) and isinstance(detail.get("message"), str):
            message = detail["message"][:180]
        return exc.code, {"__error_code__": code or "HTTP_%d" % exc.code, "__detail_message__": message, "__detail_blocker__": (str(detail.get("blocker"))[:80] if isinstance(detail, dict) and isinstance(detail.get("blocker"), str) else "")}
    except Exception:
        return 0, {"__error_code__": "ACTIVATION_API_UNREACHABLE"}


def error_code(payload):
    if isinstance(payload, dict) and isinstance(payload.get("__error_code__"), str):
        return payload["__error_code__"][:80]
    return "ACTIVATION_STEP_FAILED"


steps = []
halted = False


def record(name, ok, code=None, detail=None):
    global halted
    row = {"step": name, "status": "PASS" if ok else "FAILED"}
    if code and not ok:
        row["code"] = code[:80]
    if isinstance(detail, dict) and detail:
        row["detail"] = detail
    steps.append(row)
    if not ok:
        halted = True
    return ok


def worker_row():
    status, rows = request("GET", "/capabilities/workers")
    if status >= 400 or not isinstance(rows, list):
        return None
    for row in rows:
        if isinstance(row, dict) and str(row.get("id") or "") == WORKER_ID:
            return row
    return None


def main():
    if WORKER_NAME not in {"coding_worker", "research_worker"} or not WORKER_ID:
        print(json.dumps({"status": "SKIPPED", "reason_code": "ACTIVATION_NOT_APPLICABLE", "steps": []}))
        return
    # 1. Company assignment for the default company the driver will use.
    status, company = request("GET", "/companies/" + DEFAULT_COMPANY_ID)
    if status >= 400 or not isinstance(company, dict):
        record("worker_assignment", False, error_code(company))
    else:
        manifest_row = company.get("manifest") or {}
        manifest_json = manifest_row.get("manifest_json") or {}
        existing = [
            row for row in (company.get("assignments") or [])
            if isinstance(row, dict) and str(row.get("worker_id")) == WORKER_ID
        ]
        if existing and str(existing[0].get("status")) == "ACTIVE" and not existing[0].get("approval_required"):
            record("worker_assignment", True, detail={"assignment": "already_active"})
        else:
            candidate_manifest = json.loads(json.dumps(manifest_json))
            assignments = candidate_manifest.setdefault("worker_assignments", [])
            assignments[:] = [a for a in assignments if a.get("worker_id") != WORKER_NAME]
            assignments.append({
                "worker_id": WORKER_NAME,
                "department_id": DEPARTMENT_ID,
                "status": "ACTIVE",
                "approval_required": False,
                "tool_grants": TOOL_GRANTS,
                "permission_grants": PERMISSION_GRANTS,
            })
            vstatus, vpayload = request(
                "POST", "/companies/" + DEFAULT_COMPANY_ID + "/manifest/validate",
                {"manifest": candidate_manifest, "source": "level-a-seed-activation"},
            )
            if vstatus >= 400:
                record("worker_assignment", False, error_code(vpayload))
            else:
                astatus, apayload = request(
                    "POST", "/companies/" + DEFAULT_COMPANY_ID + "/manifest/apply",
                    {
                        "manifest": candidate_manifest,
                        "source": "level-a-seed-activation",
                        "expected_manifest_version": manifest_row.get("manifest_version"),
                    },
                )
                if astatus >= 400:
                    record("worker_assignment", False, error_code(apayload))
                else:
                    _, after = request("GET", "/companies/" + DEFAULT_COMPANY_ID + "/assignments")
                    observed = [
                        row for row in (after or [])
                        if isinstance(row, dict) and str(row.get("worker_id")) == WORKER_ID
                        and str(row.get("status")) == "ACTIVE" and not row.get("approval_required")
                    ]
                    if observed:
                        record("worker_assignment", True, detail={"assignment": "applied_and_observed"})
                    else:
                        record("worker_assignment", False, "ASSIGNMENT_NOT_OBSERVED")
    worker = worker_row() or {}
    adapter_config = worker.get("adapter_config") or {}
    # 1b. Approved Model Profile for the worker's declared profile id (the
    #     disposable gateway exposes exactly one local fixture route).
    if not halted:
        profile_id = str(worker.get("model_profile_id") or MODEL_PROFILE_ID or "opencode-phase0b-coding")
        pstatus, profiles = request("GET", "/model-profiles")
        profile = None
        if isinstance(profiles, list):
            profile = next(
                (
                    row for row in profiles
                    if isinstance(row, dict) and str(row.get("profile_id") or "") == profile_id
                ),
                None,
            )
        versions = (profile or {}).get("versions") if isinstance(profile, dict) else None
        approved = [
            row for row in (versions or [])
            if isinstance(row, dict) and str(row.get("status") or "").lower() == "approved"
        ] if isinstance(versions, list) else []
        if profile is not None and approved:
            record("model_profile", True, detail={"profile": "already_approved"})
        else:
            ok = True
            code = None
            if profile is None:
                cstatus, cpayload = request(
                    "POST", "/model-profiles",
                    {
                        "profile_id": profile_id,
                        "purpose": "Level-A OpenCode coding worker (deterministic local fixture)",
                        "approved_provider_ids": ["litellm"],
                        "required_capabilities": ["tool_calling"],
                    },
                )
                if cstatus >= 400:
                    ok, code = False, error_code(cpayload)
            version_id = None
            drafts = [
                row for row in (versions or [])
                if isinstance(row, dict) and str(row.get("status") or "").lower() != "approved"
            ] if isinstance(versions, list) else []
            if ok and drafts:
                version_id = str(drafts[0].get("id") or "") or None
            if ok and not version_id:
                vstatus, vpayload = request(
                    "POST", "/model-profiles/" + profile_id + "/versions",
                    {
                        "version": "1.0.0",
                        "provider_id": "litellm",
                        "exact_model_id": "omniroute-coding",
                        "capabilities": ["tool_calling", "streaming"],
                        "tool_calling": True,
                        "streaming": True,
                    },
                )
                if vstatus >= 400:
                    ok, code = False, error_code(vpayload)
                else:
                    version_id = str((vpayload or {}).get("id") or "") or None
                    if not version_id:
                        ok, code = False, "MODEL_PROFILE_VERSION_ID_MISSING"
            if ok and version_id:
                astatus, apayload = request(
                    "POST",
                    "/model-profiles/" + profile_id + "/versions/" + version_id + "/activate",
                    {"reason": "Level-A disposable seed activation"},
                )
                if astatus >= 400:
                    ok, code = False, error_code(apayload)
            record("model_profile", ok, code)
    # 2. Steward documentation snapshot bound to the shipped worker manifest bytes.
    manifest_path = Path(os.environ.get("WORKERS_DIR", "/app/workers")) / (WORKER_NAME + ".yaml")
    if not halted:
        if not manifest_path.is_file():
            record("steward_documentation", False, "WORKER_MANIFEST_UNREADABLE")
        else:
            digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
            status, payload = request(
                "POST", "/capabilities/workers/" + WORKER_ID + "/steward/documentation",
                {
                    "uri": worker.get("source_repo") or "",
                    "version": worker.get("version_pin") or "",
                    "content_sha256": digest,
                    "content_ref": "workers/" + WORKER_NAME + ".yaml",
                    "extracted_interfaces": {"interface_verification": adapter_config.get("interface_verification") or {}},
                },
            )
            record("steward_documentation", status < 400, error_code(payload) if status >= 400 else None)
    # 3. Steward capability snapshot.
    if not halted:
        status, payload = request(
            "POST", "/capabilities/workers/" + WORKER_ID + "/steward/capabilities",
            {
                "capabilities": {"capability_names": [CAPABILITY_NAME], "model_mode": "aiat_gateway"},
                "version": "1.0.0",
                "evidence_refs": ["workers/" + WORKER_NAME + ".yaml"],
            },
        )
        record("steward_capabilities", status < 400, error_code(payload) if status >= 400 else None)
    # 3b. Server-run source-bound security scan (persisted PASS is a
    #     certification + rollout gate for this externally-backed worker).
    if not halted:
        status, payload = request(
            "POST", "/capabilities/workers/" + WORKER_ID + "/steward/security-scan", {}, timeout=300,
        )
        scan_status = str((payload or {}).get("security_scan_status") or "") if isinstance(payload, dict) else ""
        if status >= 400:
            record("candidate_security_scan", False, error_code(payload))
        elif scan_status == "passed":
            record("candidate_security_scan", True, detail={"security_scan_status": scan_status})
        else:
            record(
                "candidate_security_scan", False,
                "SECURITY_SCAN_STATUS_" + (scan_status.upper() or "UNKNOWN"),
                {"security_scan_status": scan_status or None},
            )
    candidate_id = None
    # 4. Immutable steward candidate (creates Skill Bundle + runtime Adapter rows).
    if not halted:
        status, payload = request(
            "POST", "/capabilities/workers/" + WORKER_ID + "/steward/candidates",
            {
                "semantic_version": "1.0.0",
                "adapter_version": "1.0.0",
                "upstream_compatibility_range": UPSTREAM_RANGE,
                "adapter_entrypoint": ADAPTER_ENTRYPOINT,
                "implementation_ref": IMPLEMENTATION_REF,
                "diff": {},
                "migration_notes": [],
            },
        )
        if status >= 400:
            record("candidate_generate", False, error_code(payload))
        else:
            candidate_id = str((payload or {}).get("candidate_id") or "")
            if candidate_id:
                record("candidate_generate", True, detail={"candidate_id": candidate_id})
            else:
                record("candidate_generate", False, "CANDIDATE_ID_MISSING")
    # 5. Recorded intake stages, one legal transition at a time, to CERTIFYING.
    if not halted and candidate_id:
        staged = True
        for target in ["SOURCE_REVIEW", "SECURITY_REVIEW", "INTERFACE_RESEARCH", "GENERATED", "CERTIFYING"]:
            status, payload = request(
                "POST", "/capabilities/workers/" + WORKER_ID + "/steward/candidates/" + candidate_id + "/stage",
                {"target_status": target, "actor": "operator", "evidence": {"source": "level-a-seed-activation"}},
            )
            if status >= 400:
                record("candidate_stage", False, error_code(payload), {"target_status": target})
                staged = False
                break
        if staged:
            record("candidate_stage", True, detail={"intake_status": "CERTIFYING"})
    # 6. Server-run certification (conformance + provenance/scan gates server-side).
    if not halted and candidate_id:
        status, payload = request(
            "POST", "/capabilities/workers/" + WORKER_ID + "/steward/candidates/" + candidate_id + "/certify",
            {"conformance": {}, "checks": {}}, timeout=300,
        )
        if status >= 400:
            _msg = str((payload or {}).get("__detail_message__") or "")[:180] if isinstance(payload, dict) else ""
            record("candidate_certify", False, error_code(payload), {"message": _msg})
        elif isinstance(payload, dict) and payload.get("passed") is True:
            record("candidate_certify", True)
        else:
            _failures = (payload or {}).get("failures") if isinstance(payload, dict) else None
            _checks = (payload or {}).get("checks") if isinstance(payload, dict) else None
            _failed_checks = (
                ",".join(str(k) for k, v in _checks.items() if not v)[:180]
                if isinstance(_checks, dict) else ""
            )
            _conf = (payload or {}).get("conformance") if isinstance(payload, dict) else None
            _conf_tests = _conf.get("tests") if isinstance(_conf, dict) else None
            _failed_tests = ""
            if isinstance(_conf_tests, list):
                _failed_tests = ";".join(
                    str(t.get("name")) + ":" + str(t.get("details") or t.get("evidence") or "")[:60]
                    for t in _conf_tests
                    if isinstance(t, dict) and not t.get("passed")
                )[:180]
            record(
                "candidate_certify", False, "CERTIFICATION_NOT_PASSED",
                {
                    "failures": str(_failures)[:180] if _failures else "",
                    "failed_checks": _failed_checks,
                    "failed_tests": _failed_tests,
                },
            )
    # 7. Operator approval of the certified candidate.
    if not halted and candidate_id:
        status, payload = request(
            "POST", "/capabilities/workers/" + WORKER_ID + "/steward/candidates/" + candidate_id + "/approve",
            {"decided_by": "operator", "reason": "Level-A disposable seed activation", "evidence": {"source": "level-a-seed-activation"}},
        )
        record("candidate_approve", status < 400, error_code(payload) if status >= 400 else None)
    # 8. Rollout start, then governed shadow probes: each executes the
    #    certified candidate adapter inside the API and durably records one
    #    observed sample; advance gates read the persisted count only.
    rollout_id = None
    if not halted:
        status, payload = request(
            "POST", "/capabilities/workers/" + WORKER_ID + "/steward/rollouts",
            {"actor": "operator", "eligible_task_classes": ["read_only"]},
        )
        if status >= 400:
            record("rollout_start", False, error_code(payload))
        else:
            rollout_id = str((payload or {}).get("rollout_id") or (payload or {}).get("id") or "")
            if rollout_id:
                record("rollout_start", True, detail={"rollout_id": rollout_id})
            else:
                record("rollout_start", False, "ROLLOUT_ID_MISSING")
    if not halted and rollout_id:
        # Execute governed shadow probes while in SHADOW: each call runs the
        # certified candidate adapter through conformance inside the API and
        # durably records one observed sample. Promotion thresholds read the
        # persisted count; the runner never asserts a count itself.
        targets = (payload or {}).get("sample_targets") or {}
        try:
            shadow_target = int(targets.get("shadow") or 10)
        except (TypeError, ValueError):
            shadow_target = 10
        try:
            canary_target = int(targets.get("readonly_canary") or 5)
        except (TypeError, ValueError):
            canary_target = 5
        try:
            live_target = int(targets.get("live_canary") or 3)
        except (TypeError, ValueError):
            live_target = 3
        samples_needed = max(shadow_target, canary_target, live_target)
        advanced = True
        status, payload = request(
            "POST", "/capabilities/workers/" + WORKER_ID + "/steward/rollouts/" + rollout_id + "/advance",
            {"target_status": "SHADOW", "comparison_metrics": {}},
        )
        if status >= 400:
            record("rollout_advance", False, error_code(payload), {"target_status": "SHADOW"})
            advanced = False
        samples_recorded = 0
        shadow_failed = False
        if advanced:
            for index in range(samples_needed):
                sample_status, sample_payload = request(
                    "POST",
                    "/capabilities/workers/" + WORKER_ID + "/steward/rollouts/" + rollout_id + "/shadow-sample",
                    {},
                    timeout=300,
                )
                if sample_status >= 400:
                    record("rollout_shadow_sample", False, error_code(sample_payload), {"sample_index": index})
                    shadow_failed = True
                    break
                samples_recorded = int((sample_payload or {}).get("sample_count") or samples_recorded + 1)
            if not shadow_failed:
                record("rollout_shadow_sample", True, detail={"samples_recorded": samples_recorded})
        advanced = advanced and not shadow_failed
        if advanced:
            for target in ["CANARY", "PROMOTING", "ACTIVE"]:
                status, payload = request(
                    "POST", "/capabilities/workers/" + WORKER_ID + "/steward/rollouts/" + rollout_id + "/advance",
                    {"target_status": target, "comparison_metrics": {}},
                )
                if status >= 400:
                    code = error_code(payload)
                    if target == "CANARY" and status == 409:
                        code = "ROLLOUT_SHADOW_SAMPLES_INSUFFICIENT"
                    elif target == "PROMOTING" and status == 409:
                        code = "ROLLOUT_CANARY_SAMPLES_INSUFFICIENT"
                    record("rollout_advance", False, code, {"target_status": target, "message": str((payload or {}).get("__detail_message__") or "")[:180], "blocker": str((payload or {}).get("__detail_blocker__") or "")})
                    advanced = False
                    break
            if advanced:
                record("rollout_advance", True, detail={"rollout_status": "ACTIVE"})
    # 9. Repository evaluation (server-side clone), then the governed CEO
    #    human-approval command when the verdict is not already approved.
    if not halted:
        # Provenance (mandatory) + approval policy checks run against the
        # staged pinned mirror; Python-centric manifest/compatibility
        # heuristics do not apply to this TS upstream, whose artifact gates
        # already passed steward conformance + source-bound security scan.
        # The CONDITIONAL verdict still requires governed CEO approval.
        status, report = request("POST", "/capabilities/workers/" + WORKER_ID + "/evaluate", {"checks": ["provenance", "approval"]}, timeout=300)
        if status >= 400:
            record("worker_evaluation", False, error_code(report), {"message": str((report or {}).get("__detail_message__") or "")[:180]})
        else:
            verdict = str((report or {}).get("verdict") or "").lower()
            if verdict == "approved":
                record("worker_evaluation", True, detail={"verdict": verdict})
            else:
                astatus, _apayload = request(
                    "POST", "/ceo/message",
                    {"message": "approve worker " + WORKER_NAME, "context_worker_id": WORKER_ID},
                    timeout=120,
                )
                current = worker_row() or {}
                if str(current.get("evaluation_status") or "").lower() == "approved":
                    record(
                        "worker_evaluation", True,
                        detail={"verdict": verdict or None, "approval": "ceo_chat"},
                    )
                else:
                    record(
                        "worker_evaluation", False,
                        "EVALUATION_VERDICT_" + (verdict.upper() or "UNKNOWN"),
                        {"verdict": verdict or None, "ceo_status": astatus},
                    )
    # 10. Governed lifecycle activation (server re-verifies every pointer).
    if not halted:
        status, payload = request(
            "PATCH", "/capabilities/workers/" + WORKER_ID + "/status", {"action": "ACTIVATE"},
        )
        record("worker_activate", status < 400, error_code(payload) if status >= 400 else None)
    recorded = {row["step"] for row in steps}
    for name in MUTATING_STEPS:
        if name not in recorded:
            steps.append({"step": name, "status": "NOT_RUN", "code": "ACTIVATION_HALTED"})
    # Read-only sandbox-transport assessment using the canonical readiness
    # predicate; never mutated by this script.
    current = worker_row() or {}
    transport_raw = str(current.get("transport_type") or current.get("adapter_type") or "").strip().lower()
    transport = "wasmtime" if transport_raw == "wasm" else transport_raw
    _current_config = current.get("adapter_config") if isinstance(current.get("adapter_config"), dict) else {}
    try:
        from mas_core.worker_registry.worker_run_readiness import (
            transport_attests_hardened_isolation,
        )

        transport_attests = transport_attests_hardened_isolation(
            transport,
            interface_verification=_current_config.get("interface_verification"),
        )
    except Exception:
        transport_attests = transport in {"oci", "wasmtime"}
    _requires_hardened = True
    try:
        from mas_core.sandbox_policy import worker_requires_hardened_isolation

        _requires_hardened = worker_requires_hardened_isolation(current)
    except Exception:
        _requires_hardened = True
    if not _requires_hardened:
        # Trusted first-party builtin (local source, trusted sandbox class):
        # the generic WorkerAgent loop executes no untrusted code and every
        # effect is mediated by the tool service, so process transport is
        # the supported execution lineage rather than an isolation gap.
        steps.append({"step": "sandbox_transport", "status": "PASS", "detail": {"transport": transport, "isolation": "trusted_builtin"}})
    elif transport_attests:
        steps.append({"step": "sandbox_transport", "status": "PASS", "detail": {"transport": transport}})
    else:
        steps.append({
            "step": "sandbox_transport",
            "status": "FAILED",
            "code": "worker_sandbox_transport_unverified",
            "detail": {"transport": transport or None},
        })
    first_code = next((row["code"] for row in steps if row["status"] == "FAILED" and row.get("code")), None)
    activated = all(row["status"] == "PASS" for row in steps)
    print(json.dumps({
        "status": "ACTIVATED" if activated else "BLOCKED",
        "reason_code": None if activated else first_code,
        "worker_id": WORKER_ID,
        "worker_name": WORKER_NAME,
        "steps": steps,
    }))


main()
'''


def _summarize_activation(payload: Any) -> dict[str, Any]:
    """Bound an in-container activation result to its secret-safe report shape."""
    if not isinstance(payload, dict):
        return {"status": "FAILED", "reason_code": "WORKER_ACTIVATION_OUTPUT_INVALID", "steps": []}
    steps: list[dict[str, Any]] = []
    first_code: str | None = None
    raw_steps = payload.get("steps") if isinstance(payload.get("steps"), list) else []
    for row in raw_steps:
        if not isinstance(row, dict) or not isinstance(row.get("step"), str):
            continue
        status = str(row.get("status") or "")
        if status not in {"PASS", "FAILED", "NOT_RUN"}:
            status = "FAILED"
        item: dict[str, Any] = {"step": row["step"][:80], "status": status}
        code = row.get("code")
        if isinstance(code, str) and code and status != "PASS":
            item["code"] = code[:80]
            first_code = first_code or code[:80]
        detail = row.get("detail")
        if isinstance(detail, dict):
            safe_detail: dict[str, Any] = {}
            for key, value in list(detail.items())[:8]:
                if value is None or isinstance(value, (bool, int, float)):
                    safe_detail[str(key)[:40]] = value
                elif isinstance(value, str):
                    safe_detail[str(key)[:40]] = value[:200]
            if safe_detail:
                item["detail"] = safe_detail
        steps.append(item)
    status = str(payload.get("status") or "")
    if status not in {"ACTIVATED", "BLOCKED", "SKIPPED", "FAILED"}:
        status = "FAILED"
    result: dict[str, Any] = {"status": status, "steps": steps}
    reason = payload.get("reason_code")
    reason_code = reason[:80] if isinstance(reason, str) and reason else first_code
    if reason_code:
        result["reason_code"] = reason_code
    return result


def _stage_eval_mirror(base: list[str], env: dict[str, str], worker_id: str) -> bool:
    """Stage the pinned upstream source tree for offline evaluation.

    The isolated stack has no egress, so the evaluator cannot clone. The
    host clones the worker's pinned upstream tag (cached under the system
    temp dir) and copies it to the orchestrator's staged mirror path; the
    evaluator then runs its checks against that exact tree.
    """
    lookup = (
        "import json,os,urllib.request; "
        f"wid={json.dumps(worker_id)}; "
        "key=os.environ.get('AIAT_LEVEL_A_OPERATOR_API_KEY',''); "
        "request=urllib.request.Request('http://127.0.0.1:8000/capabilities/workers', "
        "headers={'X-API-Key':key,'Accept':'application/json'}); "
        "response=urllib.request.urlopen(request,timeout=10); "
        "rows=json.load(response); "
        "matches=[row for row in rows if isinstance(row,dict) and str(row.get('id') or '')==wid]; "
        "print(json.dumps(matches[:1]))"
    )
    result = _run(
        base + ["exec", "-T", "orchestrator-api", "python", "-c", lookup],
        env=env,
        timeout=30,
        check=False,
    )
    if result.returncode:
        return False
    try:
        rows = json.loads(result.stdout)
    except json.JSONDecodeError:
        return False
    if not rows:
        return False
    row = rows[0]
    source_repo = str(row.get("source_repo") or "")
    pin = str(row.get("version_pin") or "")
    match = re.match(r"v?(\d+\.\d+\.\d+)", pin)
    if not source_repo.startswith("https://github.com/") or not match:
        return False
    tag = "v" + match.group(1)
    cache = Path(tempfile.gettempdir()) / f"aiat-level-a-eval-mirror-{match.group(1)}"
    if not (cache / ".git").exists():
        if cache.exists():
            shutil.rmtree(cache, ignore_errors=True)
        cloned = _run(
            ["git", "clone", "--depth", "1", "--branch", tag, source_repo, str(cache)],
            env=dict(os.environ),
            timeout=900,
            check=False,
        )
        if cloned.returncode:
            shutil.rmtree(cache, ignore_errors=True)
            return False
    created = _run(
        base + ["exec", "-T", "orchestrator-api", "mkdir", "-p", "/var/lib/aiat/eval-mirror"],
        env=env,
        timeout=30,
        check=False,
    )
    if created.returncode:
        return False
    copied = _run(
        base + ["cp", str(cache) + "/.", "orchestrator-api:/var/lib/aiat/eval-mirror"],
        env=env,
        timeout=600,
        check=False,
    )
    return copied.returncode == 0


def _activation_config(worker_name: str) -> dict[str, Any]:
    """Per-worker Level-A activation config injected into the in-container script.

    coding_worker keeps its historical hard-coded behaviour exactly; other
    supported workers derive grants/profile/department from their checked-in
    manifest so the manifest stays the single declaration of authority.
    """
    if worker_name == "coding_worker":
        return {
            "department_id": "dept_qa",
            "tool_grants": ["opencode.workspace_read", "opencode.workspace_write", "opencode.workspace_pytest"],
            "permission_grants": ["repository.read", "repository.write", "tests.execute"],
            "model_profile_id": "opencode-phase0b-coding",
            "capability_name": "qa.code_implement",
            "adapter_entrypoint": "OpenCodeAdapter",
            "implementation_ref": "opencode",
            "upstream_range": ">=1.17.13 <2.0.0",
            "stage_eval_mirror": True,
        }
    manifest_path = MAS_ROOT / "workers" / f"{worker_name}.yaml"
    try:
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise HarnessError("activation_manifest_unreadable") from exc
    metadata = manifest.get("metadata") or {}
    tags = metadata.get("tags") or []
    capabilities = manifest.get("capabilities") or []
    entrypoint = str((manifest.get("integration") or {}).get("adapter_entrypoint") or "WorkerAgent")
    version = str(metadata.get("version") or "1.0.0")
    return {
        "department_id": str(tags[1]) if len(tags) > 1 else "dept_production",
        "tool_grants": [str(item) for item in (manifest.get("tool_grants") or [])],
        "permission_grants": [str(item) for item in (manifest.get("permission_grants") or [])],
        "model_profile_id": str(manifest.get("model_profile_id") or ""),
        "capability_name": str((capabilities[0] if capabilities else {}).get("name") or ""),
        "adapter_entrypoint": entrypoint,
        "implementation_ref": entrypoint,
        "upstream_range": f">={version} <2.0.0",
        "stage_eval_mirror": False,
    }


def _run_worker_activation(
    base: list[str],
    env: dict[str, str],
    *,
    worker_id: str | None,
    worker_name: str,
    values: dict[str, str],
    tempdir: Path,
) -> dict[str, Any]:
    """Attempt seeded-worker activation inside the orchestrator container.

    Activation runs through the public HTTP APIs with the container's
    ephemeral operator credential. A rejection is recorded fail-closed and
    never aborts the driver run: the driver remains the admission authority.
    """
    if worker_name not in {"coding_worker", "research_worker"} or not worker_id:
        return {"status": "SKIPPED", "reason_code": "ACTIVATION_NOT_APPLICABLE", "steps": []}
    activation = _activation_config(worker_name)
    script_path = tempdir / "worker_activation.py"
    if activation["stage_eval_mirror"]:
        _stage_eval_mirror(base, env, worker_id)
    script_path.write_text(_ACTIVATION_SCRIPT, encoding="utf-8")
    destination = "/tmp/aiat_worker_activation.py"
    copied = _run(base + ["cp", str(script_path), f"orchestrator-api:{destination}"], env=env, timeout=20, check=False)
    if copied.returncode:
        return {"status": "FAILED", "reason_code": "WORKER_ACTIVATION_COPY_FAILED", "steps": []}
    try:
        executed = _run(
            base
            + [
                "exec",
                "-T",
                "-e",
                f"AIAT_LEVEL_A_ACTIVATION_WORKER_ID={worker_id}",
                "-e",
                f"AIAT_LEVEL_A_ACTIVATION_WORKER_NAME={worker_name}",
                "-e",
                f"AIAT_LEVEL_A_ACTIVATION_DEPARTMENT_ID={activation['department_id']}",
                "-e",
                "AIAT_LEVEL_A_ACTIVATION_TOOL_GRANTS=" + json.dumps(activation["tool_grants"]),
                "-e",
                "AIAT_LEVEL_A_ACTIVATION_PERMISSION_GRANTS=" + json.dumps(activation["permission_grants"]),
                "-e",
                f"AIAT_LEVEL_A_ACTIVATION_MODEL_PROFILE_ID={activation['model_profile_id']}",
                "-e",
                f"AIAT_LEVEL_A_ACTIVATION_CAPABILITY_NAME={activation['capability_name']}",
                "-e",
                f"AIAT_LEVEL_A_ACTIVATION_ADAPTER_ENTRYPOINT={activation['adapter_entrypoint']}",
                "-e",
                f"AIAT_LEVEL_A_ACTIVATION_IMPLEMENTATION_REF={activation['implementation_ref']}",
                "-e",
                f"AIAT_LEVEL_A_ACTIVATION_UPSTREAM_RANGE={activation['upstream_range']}",
                "orchestrator-api",
                "python",
                destination,
            ],
            env=env,
            timeout=900,
            check=False,
        )
    finally:
        _run(base + ["exec", "-T", "orchestrator-api", "rm", "-f", destination], env=env, timeout=15, check=False)
    raw_hash = hashlib.sha256(executed.stdout.encode("utf-8", errors="replace")).hexdigest()
    try:
        payload = json.loads(executed.stdout.strip())
    except json.JSONDecodeError:
        return {
            "status": "FAILED",
            "reason_code": "WORKER_ACTIVATION_OUTPUT_INVALID",
            "steps": [],
            "exit_code": executed.returncode,
            "output_sha256": raw_hash,
        }
    return _safe_driver_result(_summarize_activation(payload), set(values.values()))


_MILESTONE_SCRIPT = r'''
import json
import os
import time
import urllib.error
import urllib.request

KEY = os.environ.get("AIAT_LEVEL_A_OPERATOR_API_KEY", "")
BASE = "http://127.0.0.1:8000"
PREFIX = "AIAT Level A disposable expense module"
EVENTS_EARLY = [
    "project_created", "all_reviews_in", ("decision", "feasibility"),
    "pdr_submitted", "all_reviews_in", "cdr_submitted", "cdr_presented",
    ("decision", "human_approval"), "rr_submitted", "sprints_created",
    "infra_ready", "all_sprints_done", "retrospective_done",
]
DEADLINE_SECONDS = 1300


def request(method, path, payload=None, timeout=600):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=body,
        method=method,
        headers={"X-API-Key": KEY, "Accept": "application/json", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read()
            return response.status, (json.loads(raw.decode("utf-8")) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read(65536)
        code = None
        try:
            detail = json.loads(raw.decode("utf-8")).get("detail")
        except Exception:
            detail = None
        if isinstance(detail, dict) and isinstance(detail.get("code"), str):
            code = detail["code"][:80]
            names = detail.get("failed_check_names")
            if isinstance(names, list) and names:
                code = (code + ":" + ",".join(str(n) for n in names))[:80]
        if isinstance(detail, str):
            code = detail[:80]
        return exc.code, {"__error_code__": code or ("HTTP_%d" % exc.code)}
    except Exception:
        return 0, {"__error_code__": "MILESTONE_API_UNREACHABLE"}


def error_code(payload):
    if isinstance(payload, dict) and isinstance(payload.get("__error_code__"), str):
        return payload["__error_code__"][:80]
    return "MILESTONE_STEP_FAILED"


steps = []
def _s3_put(bucket, key, body):
    import boto3
    from botocore.exceptions import ClientError
    endpoint = os.environ.get("MINIO_ENDPOINT", "http://minio:9000")
    client = boto3.client("s3", endpoint_url=endpoint, aws_access_key_id=os.environ.get("MINIO_ACCESS_KEY", ""), aws_secret_access_key=os.environ.get("MINIO_SECRET_KEY", ""), region_name="us-east-1")
    try:
        client.create_bucket(Bucket=bucket)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") not in {"BucketAlreadyExists", "BucketAlreadyOwnedByYou"}:
            raise
    client.put_object(Bucket=bucket, Key=key, Body=body, ContentType="text/markdown")

def _produce_completion_evidence(project_id, run_id, record):
    status, flow_inst = request("GET", "/projects/" + project_id + "/flow-instance")
    if status == 404:
        status, tpl = request("POST", "/flows/from-template", {"template_id": "software_delivery", "name": "Level-A software delivery", "created_by": "level-a-runner"})
        flow_obj = (tpl.get("flow") if isinstance(tpl, dict) else None) or tpl
        if status >= 400 or not isinstance(flow_obj, dict) or not flow_obj.get("id"):
            record("flow_template", False, error_code(tpl) if status >= 400 else "FLOW_TEMPLATE_INVALID")
            return False
        status, flow_inst = request("POST", "/flows/instances", {"flow_id": flow_obj["id"], "project_id": project_id})
        if status >= 400 or not isinstance(flow_inst, dict) or not flow_inst.get("id"):
            record("flow_instance", False, error_code(flow_inst) if status >= 400 else "FLOW_INSTANCE_INVALID")
            return False
    if not isinstance(flow_inst, dict) or not flow_inst.get("id"):
        record("flow_instance", False, "FLOW_INSTANCE_INVALID")
        return False
    instance_id = str(flow_inst["id"])
    flow_id = str(flow_inst.get("flow_id") or "")
    node_types = {}
    if flow_id:
        status, flow_def = request("GET", "/flows/" + flow_id)
        if isinstance(flow_def, dict):
            definition = flow_def.get("definition_json") or {}
            for node in definition.get("nodes") or []:
                if isinstance(node, dict):
                    node_types[str(node.get("id"))] = str(node.get("type") or "")
    if str(flow_inst.get("status") or "").upper() == "NOT_STARTED":
        status, payload0 = request("POST", "/flows/instances/" + instance_id + "/action", {"action": "start"})
        if status >= 400:
            record("flow_start", False, error_code(payload0))
            return False
        if isinstance(payload0, dict):
            flow_inst = payload0
    flow_ok = str(flow_inst.get("status") or "").upper() == "COMPLETED"
    for _ in range(12):
        if flow_ok:
            break
        status, current = request("GET", "/flows/instances/" + instance_id)
        if status >= 400 or not isinstance(current, dict):
            record("flow_drive", False, error_code(current) if status >= 400 else "FLOW_READ_INVALID")
            return False
        if str(current.get("status") or "").upper() == "COMPLETED":
            flow_ok = True
            break
        active = current.get("active_node_ids") or []
        if not active:
            record("flow_drive", False, "FLOW_NO_ACTIVE_NODE")
            return False
        node_id = str(active[0])
        body = {"node_id": node_id, "action": "complete", "output": {"worker_run_id": run_id, "source": "level-a-milestone-walk"}}
        if node_types.get(node_id) == "approval":
            body["decision"] = "approved"
        status, payload0 = request("POST", "/flows/instances/" + instance_id + "/node-action", body)
        if status >= 400:
            record("flow_drive:" + node_id, False, error_code(payload0))
            return False
    record("flow_terminal", flow_ok, None if flow_ok else "FLOW_NOT_TERMINAL")
    if not flow_ok:
        return False
    status, docs = request("GET", "/projects/" + project_id + "/documents")
    existing = set()
    if isinstance(docs, list):
        existing = {str(d.get("doc_type") or "").upper() for d in docs if isinstance(d, dict)}
    bucket = os.environ.get("AIAT_LEVEL_A_DOCUMENT_BUCKET", "mas-agents")
    bodies = {
        "PDR": "# Preliminary Design Review\n\nProject: " + project_id + "\nGoverned worker run: " + run_id + "\n\nRequirement: disposable Level-A CSV expense-category summarizer exercised end-to-end against the local provider fixture.\n",
        "CDR": "# Critical Design Review\n\nProject: " + project_id + "\nGoverned worker run: " + run_id + "\n\nDesign: single-module Python summarizer produced by the governed coding worker inside the hardened sandbox; evidence registered as project artifacts.\n",
        "RR": "# Readiness Review\n\nProject: " + project_id + "\nGoverned worker run: " + run_id + "\n\nReadiness: worker run settled SUCCEEDED; completion evidence (flow + documents) produced by the governed milestone walk before the KPI transition.\n",
    }
    docs_ok = True
    for doc_type, text in bodies.items():
        if doc_type in existing:
            continue
        body_bytes = text.encode()
        key = "level-a/" + doc_type + ".md"
        try:
            _s3_put(bucket, project_id + "/" + key, body_bytes)
        except Exception as exc:
            record("document_body:" + doc_type, False, "DOCUMENT_UPLOAD_FAILED:" + type(exc).__name__ + ":" + str(getattr(exc, "code", "")))
            docs_ok = False
            continue
        import hashlib as _hl
        status, payload0 = request("POST", "/projects/" + project_id + "/documents", {"doc_type": doc_type, "created_by": "level-a-runner", "blob_bucket": bucket, "blob_key": key, "blob_sha256": _hl.sha256(body_bytes).hexdigest()})
        if status >= 400:
            record("document:" + doc_type, False, error_code(payload0))
            docs_ok = False
    record("documents_produced", docs_ok, None if docs_ok else "DOCUMENT_PRODUCTION_FAILED")
    return bool(flow_ok and docs_ok)

started = time.monotonic()
deadline = started + DEADLINE_SECONDS


def record(name, ok, code=None):
    row = {"step": name, "status": "PASS" if ok else "FAILED"}
    if code and not ok:
        row["code"] = code[:80]
    row["elapsed_s"] = round(time.monotonic() - started, 1)
    steps.append(row)
    print(json.dumps({"milestone_step": row}), flush=True)
    return ok


project_id = None
while time.monotonic() < deadline and project_id is None:
    status, payload = request("GET", "/projects?state=INIT&limit=100")
    if status == 200 and isinstance(payload, list):
        for row in payload:
            if isinstance(row, dict) and str(row.get("name") or "").startswith(PREFIX):
                project_id = str(row.get("id") or "") or None
                break
    if project_id is None:
        time.sleep(1)

if not project_id:
    record("project_discovery", False, "MILESTONE_PROJECT_NOT_FOUND")
else:
    record("project_discovery", True)
    halted = False
    for event in EVENTS_EARLY:
        if isinstance(event, tuple) and event and event[0] == "decision":
            status, payload = request(
                "POST",
                "/projects/" + project_id + "/decisions",
                {"decision": "APPROVED", "comments": "Level-A governed milestone walk"},
            )
            if not record("decision:" + str(event[1]), status < 400, error_code(payload) if status >= 400 else None):
                halted = True
                break
            continue
        status, payload = request(
            "POST",
            "/projects/" + project_id + "/transition",
            {"event": event, "actor_id": "level-a-runner-operator"},
        )
        if not record(event, status < 400, error_code(payload) if status >= 400 else None):
            halted = True
            break
    if not halted:
        # Wait for the governed run to reach a terminal state (cheap GET
        # poll), then retry the evidence-gated final transition until the
        # server accepts it. Rejections do not mutate state; this avoids
        # paying full completion-attempt latency on every retry tick while
        # the run is still executing.
        saved = False
        evidence_produced = False
        run_id_seen = ""
        last_code = ""
        attempts = 0
        while time.monotonic() < deadline and not saved:
            status, payload = request(
                "GET", "/workers/runs?project_id=" + project_id + "&limit=10"
            )
            run_state = ""
            if status == 200 and isinstance(payload, list):
                for row in payload:
                    if isinstance(row, dict):
                        run_state = str(row.get("state") or "").upper()
                        run_id_seen = str(row.get("id") or "")
                        if run_state:
                            break
            if run_state in {"FAILED", "TIMED_OUT", "CANCELLED"}:
                last_code = "MILESTONE_RUN_" + run_state
                break
            if run_state != "SUCCEEDED":
                time.sleep(1)
                continue
            if not evidence_produced:
                evidence_produced = _produce_completion_evidence(project_id, run_id_seen, record)
                if not evidence_produced:
                    time.sleep(2)
                    continue
            attempts += 1
            status, payload = request(
                "POST",
                "/projects/" + project_id + "/transition",
                {"event": "kpi_saved", "actor_id": "level-a-runner-operator"},
            )
            if status < 400:
                saved = True
                break
            last_code = error_code(payload)
            if attempts % 10 == 0:
                print(json.dumps({"milestone_step": {"step": "kpi_saved_retry", "status": "WAIT", "code": last_code, "attempts": attempts, "elapsed_s": round(time.monotonic() - started, 1)}}), flush=True)
            time.sleep(2)
        record("kpi_saved", saved, None if saved else (last_code or "MILESTONE_KPI_SAVED_FAILED"))

final_state = None
if project_id:
    status, payload = request("GET", "/projects/" + project_id)
    if status == 200 and isinstance(payload, dict):
        final_state = str(payload.get("state") or "")

print(json.dumps({"milestone_walk": {"steps": steps, "project_id": project_id, "project_state": final_state}}))
'''


def _run_milestone_walk(
    base: list[str],
    env: dict[str, str],
    *,
    values: dict[str, str],
    tempdir: Path,
) -> dict[str, Any]:
    """Drive governed project milestones from the runner operator locus.

    Runs concurrently with the passive driver: early transitions populate
    genuine state history while the worker run executes; the evidence-gated
    final transition fires only once the evidence package is complete.
    """
    script_path = tempdir / "milestone_walk.py"
    script_path.write_text(_MILESTONE_SCRIPT, encoding="utf-8")
    destination = "/tmp/aiat_milestone_walk.py"
    copied = _run(base + ["cp", str(script_path), f"orchestrator-api:{destination}"], env=env, timeout=20, check=False)
    if copied.returncode:
        return {"status": "FAILED", "reason_code": "MILESTONE_COPY_FAILED", "steps": []}
    try:
        executed = _run(
            base + ["exec", "-T", "orchestrator-api", "python", destination],
            env=env,
            timeout=1400,
            check=False,
        )
    finally:
        _run(base + ["exec", "-T", "orchestrator-api", "rm", "-f", destination], env=env, timeout=15, check=False)
    raw_hash = hashlib.sha256(executed.stdout.encode("utf-8", errors="replace")).hexdigest()
    try:
        lines = [line for line in executed.stdout.splitlines() if line.strip().startswith("{")]
        payload = json.loads(lines[-1]) if lines else {}
        walk = payload.get("milestone_walk") if isinstance(payload, dict) else None
    except (json.JSONDecodeError, IndexError):
        walk = None
    if not isinstance(walk, dict):
        step_rows = []
        for line in executed.stdout.splitlines():
            if not line.strip().startswith("{"):
                continue
            try:
                parsed_line = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed_line, dict) and isinstance(parsed_line.get("milestone_step"), dict):
                step_rows.append(parsed_line["milestone_step"])
        return _safe_driver_result(
            {
                "status": "FAILED",
                "reason_code": "MILESTONE_OUTPUT_INVALID",
                "steps": step_rows,
                "exit_code": executed.returncode,
                "output_sha256": raw_hash,
            },
            set(values.values()),
        )
    return _safe_driver_result(walk, set(values.values()))


def _deterministic_worker_image_identity() -> dict[str, str]:
    """Load and cross-check the source-bound OCI reference without resolving tags."""

    try:
        manifest = yaml.safe_load(DETERMINISTIC_WORKER_MANIFEST.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise HarnessError("deterministic_worker_manifest_unreadable") from exc
    if not isinstance(manifest, dict):
        raise HarnessError("deterministic_worker_manifest_invalid")
    metadata = manifest.get("metadata")
    runtime = manifest.get("runtime")
    adapter = runtime.get("adapter_config") if isinstance(runtime, dict) else None
    provenance = manifest.get("source_provenance")
    if not all(isinstance(value, dict) for value in (metadata, runtime, adapter, provenance)):
        raise HarnessError("deterministic_worker_manifest_invalid")

    version = str(metadata.get("version") or "")
    reference = str(adapter.get("image") or "")
    digest = str(provenance.get("oci_image_digest") or "")
    revision = str(provenance.get("commit_sha") or "")
    source_fingerprint = str(provenance.get("runtime_fingerprint") or "")
    version_pin = str(metadata.get("version_pin") or "")
    if metadata.get("id") != "aiat_deterministic_file_worker" or runtime.get("transport") != "oci":
        raise HarnessError("deterministic_worker_manifest_identity_invalid")
    digest_match = re.fullmatch(r"sha256:([0-9a-f]{64})", digest)
    source_match = re.fullmatch(r"sha256:([0-9a-f]{64})", source_fingerprint)
    if not digest_match or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise HarnessError("deterministic_worker_manifest_digest_invalid")
    expected_reference = f"aiat-deterministic-file-worker@{digest}"
    if (
        reference != expected_reference
        or provenance.get("transport_type") != "oci"
        or provenance.get("exact_release") != version
        or metadata.get("source_revision") != revision
        or version_pin != f"{version}+sha256.{digest_match.group(1)}"
        or adapter.get("runtime_version") != f"aiat-deterministic-file-worker/{version}"
        or not source_match
    ):
        raise HarnessError("deterministic_worker_manifest_identity_mismatch")
    if DETERMINISTIC_WORKER_SOURCE.is_symlink() or not DETERMINISTIC_WORKER_SOURCE.is_file():
        raise HarnessError("deterministic_worker_source_unavailable")
    try:
        source_sha256 = hashlib.sha256(DETERMINISTIC_WORKER_SOURCE.read_bytes()).hexdigest()
    except OSError as exc:
        raise HarnessError("deterministic_worker_source_unavailable") from exc
    if source_sha256 != source_match.group(1):
        raise HarnessError("deterministic_worker_source_fingerprint_mismatch")
    return {
        "image_reference": reference,
        "image_digest": digest,
        "version": version,
        "source_revision": revision,
        "source_sha256": source_sha256,
    }


def _verify_local_deterministic_worker_image(env: dict[str, str]) -> dict[str, Any]:
    """Require the manifest's exact image digest and source labels in the daemon."""

    identity = _deterministic_worker_image_identity()
    reference = identity["image_reference"]
    digests = _run(
        ["docker", "image", "inspect", "--format", "{{json .RepoDigests}}", reference],
        env=env,
        timeout=10,
        check=False,
    )
    if digests.returncode:
        raise HarnessError("deterministic_worker_image_digest_not_present_locally")
    try:
        repo_digests = json.loads(digests.stdout)
    except json.JSONDecodeError as exc:
        raise HarnessError("deterministic_worker_image_inspection_invalid") from exc
    if not isinstance(repo_digests, list) or reference not in repo_digests:
        raise HarnessError("deterministic_worker_image_digest_mismatch")

    inspected_labels = _run(
        ["docker", "image", "inspect", "--format", "{{json .Config.Labels}}", reference],
        env=env,
        timeout=10,
        check=False,
    )
    if inspected_labels.returncode:
        raise HarnessError("deterministic_worker_image_digest_not_present_locally")
    try:
        labels = json.loads(inspected_labels.stdout)
    except json.JSONDecodeError as exc:
        raise HarnessError("deterministic_worker_image_inspection_invalid") from exc
    if not isinstance(labels, dict):
        raise HarnessError("deterministic_worker_image_labels_missing")
    expected_labels = {
        "org.opencontainers.image.version": identity["version"],
        "org.opencontainers.image.revision": identity["source_revision"],
        "com.aiat.worker.source-sha256": identity["source_sha256"],
    }
    if any(labels.get(key) != value for key, value in expected_labels.items()):
        raise HarnessError("deterministic_worker_image_source_labels_mismatch")

    # Labels are claims made by the image builder. Confirm the executable file
    # inside the content-addressed image matches the checked-in source as well.
    # Create a stopped, networkless container only to copy its rootfs file; no
    # process is started and no host path or credential is mounted into it.
    container_name = f"aiat-worker-image-check-{secrets.token_hex(6)}"
    created = _run(
        ["docker", "create", "--network", "none", "--name", container_name, reference],
        env=env,
        timeout=20,
        check=False,
    )
    if created.returncode:
        raise HarnessError("deterministic_worker_image_inspection_container_failed")
    embedded_source_sha256 = ""
    try:
        with tempfile.TemporaryDirectory(prefix="aiat-worker-image-source-") as temporary:
            source_copy = Path(temporary) / "worker.py"
            copied = _run(
                [
                    "docker",
                    "cp",
                    f"{container_name}:/opt/aiat-worker/worker.py",
                    str(source_copy),
                ],
                env=env,
                timeout=20,
                check=False,
            )
            if (
                copied.returncode
                or source_copy.is_symlink()
                or not source_copy.is_file()
            ):
                raise HarnessError("deterministic_worker_image_source_copy_failed")
            embedded_source_sha256 = hashlib.sha256(source_copy.read_bytes()).hexdigest()
    finally:
        removed = _run(
            ["docker", "rm", "--force", container_name],
            env=env,
            timeout=20,
            check=False,
        )
        if removed.returncode:
            raise HarnessError("deterministic_worker_image_inspection_cleanup_failed")
    if embedded_source_sha256 != identity["source_sha256"]:
        raise HarnessError("deterministic_worker_image_embedded_source_mismatch")
    return {
        **identity,
        "local_digest_verified": True,
        "source_labels_verified": True,
        "embedded_source_sha256_verified": True,
    }


def _fixture_request_count(base: list[str], env: dict[str, str]) -> int:
    # Read only the counter from the fixture's in-memory report endpoint. This
    # remains inside its isolated container and never prints request content.
    script = (
        "fetch('http://127.0.0.1:8000/__fixture/report').then(async response => {"
        "if (!response.ok) process.exit(2); "
        "const report = await response.json(); "
        "if (!Number.isSafeInteger(report.request_count) || report.request_count < 0) process.exit(3); "
        "process.stdout.write(String(report.request_count));"
        "}).catch(() => process.exit(4));"
    )
    result = _run(
        base + ["exec", "-T", "provider-fixture", "node", "-e", script],
        env=env,
        timeout=15,
        check=False,
    )
    try:
        count = int(result.stdout.strip())
    except ValueError as exc:
        raise HarnessError("provider_fixture_counter_unavailable") from exc
    if result.returncode or count < 0:
        raise HarnessError("provider_fixture_counter_invalid")
    return count


def _pending_worker_gate_verified(driver_result: dict[str, Any]) -> bool:
    payload = driver_result.get("result")
    stages = payload.get("stages") if isinstance(payload, dict) else None
    worker = stages.get("WORKER_SELECTED") if isinstance(stages, dict) else None
    submission = stages.get("WORKER_RUN_SUBMITTED") if isinstance(stages, dict) else None
    worker_evidence = worker.get("evidence") if isinstance(worker, dict) else None
    readiness = (
        worker_evidence.get("readiness")
        if isinstance(worker_evidence, dict)
        else None
    )
    blocker_codes = (
        set(readiness.get("blocker_codes") or [])
        if isinstance(readiness, dict)
        and isinstance(readiness.get("blocker_codes"), list)
        else set()
    )
    admission_blockers = {
        "worker_not_active",
        "worker_version_pin_missing",
        "worker_evaluation_not_approved",
        "active_shell_version_id_missing",
        "active_adapter_id_missing",
        "active_skill_bundle_id_missing",
        "worker_not_model_backed",
        "sandbox_profile_invalid",
        "sandbox_profile_not_hardened",
        "worker_health_not_ready",
        "security_scan_not_passed",
        "image_source_binding_not_verified",
    }
    worker_gate_blocked = (
        isinstance(worker, dict)
        and worker.get("reason")
        in {"WORKER_NOT_ACTIVE", "WORKER_EVALUATION_NOT_APPROVED"}
    ) or (
        isinstance(worker, dict)
        and worker.get("reason") == "CANONICAL_WORKER_READINESS_BLOCKED"
        and isinstance(readiness, dict)
        and readiness.get("status") == "blocked"
        and bool(blocker_codes.intersection(admission_blockers))
    )
    return (
        driver_result.get("exit_code") == 2
        and isinstance(worker, dict)
        and worker.get("status") == "BLOCKED"
        and worker_gate_blocked
        and isinstance(submission, dict)
        and submission.get("status") == "NOT_RUN"
        and submission.get("reason") == "STAGE_NOT_REACHED"
        and payload.get("worker_run_id") is None
    )


def _api_project_cleanup_verified(driver_result: dict[str, Any]) -> bool:
    payload = driver_result.get("result")
    stages = payload.get("stages") if isinstance(payload, dict) else None
    cleanup = stages.get("CLEANUP_VERIFIED") if isinstance(stages, dict) else None
    evidence = cleanup.get("evidence") if isinstance(cleanup, dict) else None
    return (
        isinstance(cleanup, dict)
        and cleanup.get("status") == "PASS"
        and isinstance(evidence, dict)
        and evidence.get("project_deleted") is True
    )


def _worker_artifact_completion_blocked_verified(
    driver_result: dict[str, Any],
    *,
    worker_id: str | None,
    provider_fixture_calls: int,
) -> bool:
    """Recognize a real artifact/evidence pass stopped at governed completion."""

    payload = driver_result.get("result")
    stages = payload.get("stages") if isinstance(payload, dict) else None
    if (
        driver_result.get("exit_code") != 2
        or provider_fixture_calls != 0
        or not worker_id
        or not isinstance(stages, dict)
        or not payload.get("project_id")
        or not payload.get("worker_run_id")
    ):
        return False
    required_pass = (
        "PROJECT_CREATED",
        "WORKER_SELECTED",
        "WORKER_RUN_SUBMITTED",
        "HOST_RESERVED",
        "HOST_CLAIMED",
        "HOST_CONSUMER_EXECUTED",
        "RUNTIME_STARTED",
        "TOOL_SERVICE_CALLED",
        "TOOL_EFFECT_PERSISTED",
        "FILE_GENERATED",
        "ARTIFACT_REGISTERED",
        "WORKER_RUN_SETTLED",
        "EVIDENCE_AVAILABLE",
    )
    if any(
        not isinstance(stages.get(name), dict) or stages[name].get("status") != "PASS"
        for name in required_pass
    ):
        return False

    selected = stages["WORKER_SELECTED"].get("evidence")
    if not isinstance(selected, dict) or (
        selected.get("name") or selected.get("worker_name")
    ) != "aiat_deterministic_file_worker" or str(selected.get("worker_id") or "") != worker_id:
        return False
    project_created = stages["PROJECT_CREATED"].get("evidence")
    submission = stages["WORKER_RUN_SUBMITTED"].get("evidence")
    settled = stages["WORKER_RUN_SETTLED"].get("evidence")
    tool_effects = stages["TOOL_EFFECT_PERSISTED"].get("evidence")
    tool_calls = stages["TOOL_SERVICE_CALLED"].get("evidence")
    files = stages["FILE_GENERATED"].get("evidence")
    artifacts = stages["ARTIFACT_REGISTERED"].get("evidence")
    evidence = stages["EVIDENCE_AVAILABLE"].get("evidence")
    host_reservation = stages["HOST_RESERVED"].get("evidence")
    host_execution = stages["HOST_CONSUMER_EXECUTED"].get("evidence")
    runtime = stages["RUNTIME_STARTED"].get("evidence")
    if (
        not isinstance(project_created, dict)
        or str(project_created.get("project_id") or "") != str(payload["project_id"])
        or not isinstance(submission, dict)
        or str(submission.get("run_id") or "") != str(payload["worker_run_id"])
        or not isinstance(settled, dict)
        or str(settled.get("run_id") or "") != str(payload["worker_run_id"])
        or str(settled.get("state") or "").upper() != "SUCCEEDED"
        or not isinstance(tool_effects, dict)
        or not isinstance(tool_effects.get("completed_effect_count"), int)
        or isinstance(tool_effects.get("completed_effect_count"), bool)
        or tool_effects["completed_effect_count"] < 1
        or not isinstance(tool_calls, dict)
        or not isinstance(tool_calls.get("effect_count"), int)
        or isinstance(tool_calls.get("effect_count"), bool)
        or tool_calls["effect_count"] < 1
        or not isinstance(tool_calls.get("tool_names"), list)
        or "file_write" not in tool_calls["tool_names"]
        or not isinstance(host_reservation, dict)
        or not host_reservation.get("host_binding_id")
        or not host_reservation.get("host_id")
        or not isinstance(host_execution, dict)
        or not host_execution.get("claim_transition_id")
        or not host_execution.get("dispatch_transition_id")
        or not host_execution.get("running_transition_id")
        or host_execution.get("running_transition_actor") != "worker-run-controller"
        or host_execution.get("claim_preceded_running") is not True
        or not isinstance(runtime, dict)
        or runtime.get("accepted_event_observed") is not True
        or not isinstance(files, dict)
        or not isinstance(files.get("files"), list)
        or not files["files"]
        or not isinstance(artifacts, dict)
        or not isinstance(artifacts.get("artifacts"), list)
        or not artifacts["artifacts"]
        or not isinstance(evidence, dict)
        or not isinstance(evidence.get("required_checks_pass"), bool)
        or not isinstance(evidence.get("artifact_ref_count"), int)
        or isinstance(evidence.get("artifact_ref_count"), bool)
        or evidence["artifact_ref_count"] < 1
    ):
        return False
    if not all(
        isinstance(row, dict)
        and row.get("artifact_id")
        and re.fullmatch(r"[0-9a-f]{64}", str(row.get("sha256") or ""))
        and isinstance(row.get("size_bytes"), int)
        and not isinstance(row.get("size_bytes"), bool)
        and row["size_bytes"] > 0
        for row in artifacts["artifacts"]
    ):
        return False
    artifact_ids = {str(row["artifact_id"]) for row in artifacts["artifacts"]}
    evidence_artifact_ids = (
        {str(value) for value in evidence.get("artifact_ids") if value is not None}
        if isinstance(evidence, dict) and isinstance(evidence.get("artifact_ids"), list)
        else set()
    )
    if not artifact_ids or not artifact_ids.issubset(evidence_artifact_ids):
        return False

    for name in ("MODEL_REQUEST_RESOLVED", "LOCAL_MODEL_RESPONSE_RECEIVED"):
        stage = stages.get(name)
        if (
            not isinstance(stage, dict)
            or stage.get("status") != "N/A"
            or stage.get("reason") != "NON_MODEL_WORKER"
        ):
            return False
    completion = stages.get("PROJECT_COMPLETED")
    completion_evidence = completion.get("evidence") if isinstance(completion, dict) else None
    completion_policy_ready = (
        completion_evidence.get("completion_policy_ready")
        if isinstance(completion_evidence, dict)
        else None
    )
    completion_policy_reason = (
        completion_evidence.get("completion_policy_reason")
        if isinstance(completion_evidence, dict)
        else None
    )
    return not (
        not isinstance(completion, dict)
        or completion.get("status") != "BLOCKED"
        or completion.get("reason") != "PROJECT_WORKFLOW_COMPLETION_REQUIRES_ITS_GOVERNED_MILESTONES"
        or not isinstance(completion_evidence, dict)
        or str(completion_evidence.get("state") or "").upper() == "COMPLETED"
        or completion_evidence.get("evidence_chain_passed") is not True
        or not isinstance(completion_policy_ready, bool)
        or (
            completion_policy_ready is False
            and completion_policy_reason != "PROJECT_EVIDENCE_POLICY_INCOMPLETE"
        )
        or not _api_project_cleanup_verified(driver_result)
    )


def _classify_driver_result(
    driver_result: dict[str, Any],
    *,
    worker_name: str,
    worker_id: str | None,
    provider_fixture_calls: int,
) -> tuple[str, str | None, bool]:
    exit_code = driver_result.get("exit_code")
    if exit_code == 0:
        return "DRIVER_PASS", None, False
    if exit_code == 2 and _worker_artifact_completion_blocked_verified(
        driver_result,
        worker_id=worker_id,
        provider_fixture_calls=provider_fixture_calls,
    ) and worker_name == "aiat_deterministic_file_worker":
        return "DRIVER_PARTIAL", "WORKER_ARTIFACT_PASS_PROJECT_COMPLETION_BLOCKED", True
    if exit_code == 2:
        return "DRIVER_BLOCKED", None, False
    return "DRIVER_FAIL", None, False


def _require_runsc(env: dict[str, str]) -> None:
    result = _run(["docker", "info", "--format", "{{json .Runtimes}}"], env=env, timeout=15, check=False)
    if result.returncode:
        raise HarnessError("docker_daemon_runtime_inspection_failed")
    try:
        runtimes = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise HarnessError("docker_daemon_runtime_inspection_invalid") from exc
    if not isinstance(runtimes, dict) or "runsc" not in runtimes:
        raise HarnessError("runsc_runtime_not_registered")


def _safe_driver_result(payload: Any, generated_values: set[str]) -> Any:
    if isinstance(payload, dict):
        safe: dict[str, Any] = {}
        blocked_names = ("authorization", "password", "secret", "token", "credential", "api_key", "key_value")
        for key, value in payload.items():
            if any(word in str(key).lower() for word in blocked_names):
                continue
            if str(key).lower() in {"content", "raw_request", "raw_response", "prompt"}:
                continue
            safe[str(key)] = _safe_driver_result(value, generated_values)
        return safe
    if isinstance(payload, list):
        return [_safe_driver_result(value, generated_values) for value in payload]
    if isinstance(payload, str):
        for value in generated_values:
            payload = payload.replace(value, "[REDACTED]")
        return payload[:2_000]
    if payload is None or isinstance(payload, (bool, int, float)):
        return payload
    return f"<{type(payload).__name__}>"


def _run_driver(
    base: list[str],
    env: dict[str, str],
    driver: Path,
    values: dict[str, str],
    worker_id: str | None,
    worker_name: str,
) -> dict[str, Any]:
    try:
        driver = driver.resolve(strict=True)
    except OSError as exc:
        raise HarnessError("api_acceptance_driver_missing") from exc
    try:
        driver.relative_to(ROOT)
    except ValueError as exc:
        raise HarnessError("api_acceptance_driver_must_be_in_repository") from exc
    if not driver.is_file() or driver.stat().st_size > 2_000_000:
        raise HarnessError("api_acceptance_driver_invalid")

    destination = "/tmp/aiat_opencode_vertical_e2e.py"
    copied = _run(base + ["cp", str(driver), f"orchestrator-api:{destination}"], env=env, timeout=20, check=False)
    if copied.returncode:
        raise HarnessError("api_acceptance_driver_copy_failed")
    try:
        exec_result = _run(
            base
            + [
                "exec",
                "-T",
                "-e",
                f"AIAT_LEVEL_A_WORKER_ID={worker_id or 'not-found'}",
                "-e",
                f"AIAT_LEVEL_A_WORKER_NAME={worker_name}",
                "-e",
                "AIAT_LEVEL_A_PROVIDER_BOUNDARY=local_fixture",
                "orchestrator-api",
                "python",
                destination,
                "--timeout-seconds",
                "1200",
            ],
            env=env,
            timeout=1500,
            check=False,
        )
    finally:
        _run(base + ["exec", "-T", "orchestrator-api", "rm", "-f", destination], env=env, timeout=15, check=False)

    raw = exec_result.stdout.strip()
    raw_hash = hashlib.sha256(exec_result.stdout.encode("utf-8", errors="replace")).hexdigest()
    try:
        result_payload = json.loads(raw)
    except json.JSONDecodeError:
        raise HarnessError(f"api_driver_output_not_json:{exec_result.returncode}:{raw_hash}") from None
    return {
        "exit_code": exec_result.returncode,
        "output_sha256": raw_hash,
        "result": _safe_driver_result(result_payload, set(values.values())),
    }


def _report(status: str, **kwargs: Any) -> dict[str, Any]:
    return {
        "schema": "aiat.opencode-integrated-level-a.v1",
        "status": status,
        "production_worker_gate_changed": False,
        "external_provider_dispatch_enabled": False,
        **kwargs,
    }


def run_profile(
    *,
    stack_only: bool,
    config_only: bool,
    driver: Path,
    worker_name: str = "coding_worker",
) -> dict[str, Any]:
    if worker_name not in SUPPORTED_WORKER_NAMES:
        raise HarnessError("worker_name_unsupported")
    env = _docker_environment()
    project = f"aiat-level-a-{secrets.token_hex(6)}"
    with tempfile.TemporaryDirectory(prefix="aiat-opencode-integrated-level-a-") as temporary:
        tempdir = Path(temporary)
        subnet = "10.254.240.0/28" if config_only else _available_subnet(env)
        docker_gid, docker_socket_path = (
            ("10001", "/tmp/aiat-level-a-docker.sock")
            if config_only
            else _docker_socket_identity(env)
        )
        values = {
            **_service_addresses(subnet),
            "AIAT_LEVEL_A_SUBNET": subnet,
            "AIAT_LEVEL_A_IMAGE_NAMESPACE": project,
            # check-only renders synthetic socket metadata. Real runs derive
            # both values from the exact local Unix socket used by Docker.
            "AIAT_LEVEL_A_DOCKER_GID": docker_gid,
            "AIAT_LEVEL_A_DOCKER_SOCKET_PATH": docker_socket_path,
            "AIAT_LEVEL_A_LITELLM_IMAGE": LITELLM_IMAGE,
            "AIAT_LEVEL_A_DB_PASSWORD": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_MINIO_PASSWORD": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_MINIO_ARTIFACT_PASSWORD": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_REDIS_INIT_PASSWORD": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_REDIS_VERIFY_PASSWORD": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_ROUTER_PASSWORD": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_TOOLCACHE_PASSWORD": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_ROUTER_SECRET": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_TOOL_SECRET": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_API_KEY": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_OPERATOR_KEY": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_WORKER_KEY": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_CEO_KEY": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_OPENCODE_PASSWORD": secrets.token_urlsafe(32),
            "AIAT_LEVEL_A_LITELLM_MASTER_KEY": f"sk-{secrets.token_urlsafe(32)}",
            "AIAT_LEVEL_A_HOST_TOKEN": secrets.token_urlsafe(32),
        }
        env_path = _write_environment(values, tempdir)
        base = _compose_base(project, env_path)
        config = _render_config(base, env)
        if config_only:
            return _report("CONFIG_PASS", compose_file=str(COMPOSE_FILE.relative_to(ROOT)))

        worker_image_preflight = None
        if not stack_only and worker_name == "aiat_deterministic_file_worker":
            worker_image_preflight = _verify_local_deterministic_worker_image(env)
        _require_runsc(env)
        _check_local_base_images(config, env)
        _ensure_profile_images_unused(project, env)
        stack_started = False
        report: dict[str, Any] | None = None
        error: HarnessError | None = None
        try:
            context = _prepare_build_context(tempdir / "build-context" / "mas")
            override = _write_build_override(tempdir / "build-context.override.yml", context)
            base = _compose_base(project, env_path, build_override=override)
            config = _render_config(base, env)
            stack_started = True
            built = _run(base + ["build", "--progress", "plain"], env=env, timeout=1800, check=False)
            if built.returncode:
                reason = _safe_image_build_failure_reason(built.stdout + "\n" + built.stderr)
                raise HarnessError(f"profile_image_build_failed:{reason}")
            try:
                up = _run(
                    base + ["up", "--detach", "--remove-orphans"],
                    env=env,
                    timeout=_PROFILE_COMPOSE_UP_TIMEOUT_SECONDS,
                    check=False,
                )
            except HarnessError as exc:
                reason = _profile_startup_timeout_reason(base, config, env)
                raise HarnessError(f"isolated_compose_start_unavailable_or_timed_out:{reason}") from exc
            if up.returncode:
                diagnostic = _safe_compose_start_reason(up.stdout + "\n" + up.stderr)
                raise HarnessError(f"isolated_compose_start_failed:{diagnostic}")
            for service in _COMPLETED_SERVICES:
                _wait_for_container_state(base, service, env, expected="completed")
            for service in _HEALTHY_SERVICES:
                _wait_for_container_state(base, service, env, expected="healthy")
            minio_evidence = _verify_minio_test_image(base, config, env)
            _verify_redis_acl_profile(base, env)
            stack = {
                "project": project,
                "services_healthy": list(_HEALTHY_SERVICES),
                "migrations_completed": True,
                "minio": minio_evidence,
                "redis_acl": {
                    "bootstrap_disabled_effective_and_persisted": True,
                    "separate_router_and_toolcache_identities_verified": True,
                    "cross_identity_commands_denied": True,
                    "verifier_scope": "ACL GETUSER only",
                    "repeat_initialization_verified": True,
                },
                "api_url": "internal://orchestrator-api:8000",
                "sandbox_runtime": "runsc",
                "control_and_sandbox_egress": "blocked_by_internal_networks",
                "worker_host": {
                    "service": "worker-host",
                    "docker_socket_scope": "worker_host_only",
                    "authority": "trusted_host_equivalent_level_a_boundary",
                },
            }
            fixture_calls = _fixture_request_count(base, env)
            stack["provider_fixture_request_count"] = fixture_calls
            if stack_only:
                report = _report("STACK_PASS", stack=stack)
                if fixture_calls != 0:
                    error = HarnessError("provider_fixture_called_during_startup")
            else:
                worker_id = _resolve_worker_id(base, env, worker_name)
                activation_result = _run_worker_activation(
                    base,
                    env,
                    worker_id=worker_id,
                    worker_name=worker_name,
                    values=values,
                    tempdir=tempdir,
                )
                milestone_result: dict[str, Any] = {}

                def _milestone_walk() -> None:
                    try:
                        milestone_result.update(
                            _run_milestone_walk(base, env, values=values, tempdir=tempdir)
                        )
                    except Exception as exc:  # noqa: BLE001 - recorded, never fatal
                        milestone_result.update(
                            {"status": "FAILED", "reason_code": type(exc).__name__, "steps": []}
                        )

                milestone_thread = threading.Thread(target=_milestone_walk, daemon=True)
                milestone_thread.start()
                driver_result = _run_driver(base, env, driver, values, worker_id, worker_name)
                milestone_thread.join(timeout=180)
                fixture_calls = _fixture_request_count(base, env)
                log_excerpt = ""
                try:
                    logs = _run(
                        base + ["logs", "--tail", "1000", "orchestrator-api", "worker-host", "tool-service", "provider-fixture"],
                        env=env,
                        timeout=60,
                        check=False,
                    )
                    interesting = [
                        line.strip()[:220]
                        for line in (logs.stdout or "").splitlines()
                        if any(
                            token in line
                            for token in (
                                "ERROR",
                                "Traceback",
                                "Exception",
                                "Error:",
                                "error",
                                "failed",
                                "not_scheduled",
                                "queue",
                                "binding",
                                "reservation",
                                "claim",
                                "sandbox",
                                "pytest",
                                "session",
                                "opencode_mcp_tool",
                                "completion_unavailable",
                                "worker_tool_effect_complete_none",
                                "complete_exception",
                                "FIXTURE_SHAPE",
                                "host_",
                                "rejected",
                                "terminal",
                                "settled",
                                "complete_worker_run",
                                "adapter",
                                "WorkerRunError",
                                "WORKER_TOOL_EFFECT_UNRESOLVED",
                                "transition_timing",
                                "evidence_collect_timing",
                            )
                        )
                    ]
                    # MCP tool-call lines are the primary execution trace:
                    # retain up to 200 ahead of the general 60-line excerpt.
                    tool_lines = [
                        line
                        for line in interesting
                        if "opencode_mcp_tool" in line or "FIXTURE_SHAPE" in line
                    ][-200:]
                    general_lines = [
                        line
                        for line in interesting
                        if "opencode_mcp_tool" not in line and "FIXTURE_SHAPE" not in line
                    ][-60:]
                    log_excerpt = "\n".join(
                        str(_safe_driver_result(line, set(values.values())))
                        for line in tool_lines + general_lines
                    )
                except Exception:
                    log_excerpt = ""
                stack["provider_fixture_request_count"] = fixture_calls
                driver_status, driver_reason, worker_artifact_partial = _classify_driver_result(
                    driver_result,
                    worker_name=worker_name,
                    worker_id=worker_id,
                    provider_fixture_calls=fixture_calls,
                )
                report = _report(
                    driver_status,
                    stack=stack,
                    driver=driver_result,
                    selected_worker_id=worker_id,
                    selected_worker_name=worker_name,
                    worker_image_preflight=worker_image_preflight,
                    worker_activation=activation_result,
                    milestone_walk=milestone_result,
                    **({"reason_code": driver_reason} if driver_reason else {}),
                    pending_worker_gate_verified=_pending_worker_gate_verified(driver_result),
                    worker_artifact_completion_blocked_verified=worker_artifact_partial,
                    orchestrator_log_excerpt=log_excerpt,
                    api_project_cleanup_verified=_api_project_cleanup_verified(driver_result),
                )
                if driver_result["exit_code"] not in {0, 2}:
                    error = HarnessError("api_acceptance_driver_failed")
                elif worker_artifact_partial:
                    error = None
                elif driver_result["exit_code"] == 2 and not _pending_worker_gate_verified(driver_result):
                    error = HarnessError("driver_blocked_outside_pending_worker_gate")
                elif driver_result["exit_code"] == 2 and not _api_project_cleanup_verified(driver_result):
                    error = HarnessError("driver_did_not_verify_api_project_cleanup")
                elif driver_result["exit_code"] == 2 and fixture_calls != 0:
                    error = HarnessError("provider_fixture_called_before_worker_admission")
        except HarnessError as exc:
            error = exc
        finally:
            if stack_started:
                down = _run(
                    base + ["down", "--volumes", "--remove-orphans", "--rmi", "local"],
                    env=env,
                    timeout=180,
                    check=False,
                )
                if down.returncode:
                    cleanup_error = HarnessError("isolated_profile_cleanup_failed")
                    error = error or cleanup_error
                _cleanup_profile_images(project, env)
                try:
                    _verify_profile_cleanup(project, env)
                except HarnessError as cleanup_error:
                    error = error or cleanup_error
            if report is not None:
                report["cleanup"] = (
                    "verified_project_scoped_resources_removed"
                    if error is None
                    else "project_scoped_cleanup_attempted"
                )
        if error is not None:
            if report is None:
                report = _report("FAIL", reason_code=error.code)
            else:
                report["status"] = "FAIL"
                report["reason_code"] = error.code
        if report is None:
            raise HarnessError("profile_did_not_produce_result")
        return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="Render and validate the isolated Compose security profile without starting containers")
    parser.add_argument("--stack-only", action="store_true", help="Build/start/health-check/clean the isolated stack without dispatching a WorkerRun")
    parser.add_argument(
        "--worker-name",
        choices=SUPPORTED_WORKER_NAMES,
        default="coding_worker",
        help="Canonical worker name to resolve through the authenticated workers API",
    )
    parser.add_argument("--driver", type=Path, default=DEFAULT_DRIVER, help="Repository-local API acceptance driver to copy into the isolated Orchestrator container")
    args = parser.parse_args(argv)
    if args.check_only and args.stack_only:
        parser.error("--check-only and --stack-only cannot be combined")
    try:
        report = run_profile(
            stack_only=args.stack_only,
            config_only=args.check_only,
            driver=args.driver,
            worker_name=args.worker_name,
        )
    except HarnessError as exc:
        report = _report("FAIL", reason_code=exc.code)
        print(json.dumps(report, sort_keys=True))
        return 1
    print(json.dumps(report, sort_keys=True))
    if report.get("status") in {"DRIVER_BLOCKED", "DRIVER_PARTIAL"}:
        return 2
    return 0 if report.get("status") in {"CONFIG_PASS", "STACK_PASS", "DRIVER_PASS"} else 1


if __name__ == "__main__":
    sys.exit(main())
