"""Deterministic API and protocol contract checks."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
SCRIPT = SCRIPTS / "check_api_contract.py"
TYPESCRIPT_SCRIPT = SCRIPTS / "generate_typescript_api.py"
PYTHON_SCRIPT = SCRIPTS / "generate_python_api.py"
BFF_SCRIPT = SCRIPTS / "bff_spec_gen.py"
STREAM_SCRIPT = SCRIPTS / "stream_spec_registry.py"
DRIFT_SCRIPT = SCRIPTS / "check_api_contract_drift.py"
MAS_ROOT = Path(__file__).resolve().parents[3]
OPENAPI_ARTIFACT = MAS_ROOT / "schemas" / "http" / "orchestrator.openapi.json"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        check=False,
        capture_output=True,
        text=True,
    )


def test_checked_in_api_and_protocol_contracts_match_runtime() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--json"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "pass"
    assert report["openapi"]["path_count"] >= 200
    assert report["protocol"]["protocol_version"] == "aiat.v1"
    assert report["python_sdk"]["model_count"] == 148
    assert report["python_sdk"]["operation_count"] == 285
    assert report["dashboard_bff"]["route_count"] > 100
    assert report["dashboard_bff"]["operation_count"] >= report["dashboard_bff"]["route_count"]
    assert report["stream_registry"]["endpoint_count"] >= 2
    assert report["stream_registry"]["endpoint_count"] == (
        report["stream_registry"]["orchestrator_count"] + report["stream_registry"]["dashboard_count"]
    )


def test_dashboard_typescript_contract_is_not_stale() -> None:
    result = subprocess.run(
        [sys.executable, str(TYPESCRIPT_SCRIPT), "--check"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "148 models" in result.stdout
    assert "285 operations" in result.stdout


def test_bff_inventory_is_deterministic_and_complete(tmp_path: Path) -> None:
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    for output in (first, second):
        result = _run(str(BFF_SCRIPT), "--write", "--output", str(output), "--json")
        assert result.returncode == 0, result.stderr
    assert first.read_bytes() == second.read_bytes()

    report = json.loads(first.read_text(encoding="utf-8"))
    routes = report["routes"]
    assert report["route_count"] == len(routes) > 100
    assert report["operation_count"] == sum(len(r["methods"]) for r in routes)
    paths = [r["path"] for r in routes]
    assert paths == sorted(paths)
    assert len(paths) == len(set(paths))
    stewards = next(r for r in routes if "[[...action]]" in r["path"])
    assert stewards["params"] == ["worker_id", "action"]
    assert stewards["methods"] == sorted(stewards["methods"])


def test_bff_inventory_check_detects_tampered_copy(tmp_path: Path) -> None:
    tampered = tmp_path / "dashboard-bff.json"
    result = _run(str(BFF_SCRIPT), "--write", "--output", str(tampered))
    assert result.returncode == 0, result.stderr
    data = json.loads(tampered.read_text(encoding="utf-8"))
    data["routes"][0]["methods"] = ["DELETE"]
    tampered.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    result = _run(str(BFF_SCRIPT), "--check", "--output", str(tampered), "--json")
    assert result.returncode == 1
    assert json.loads(result.stdout)["status"] == "fail"


def test_stream_registry_is_deterministic_and_sane(tmp_path: Path) -> None:
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    for output in (first, second):
        result = _run(
            str(STREAM_SCRIPT),
            "--write",
            "--openapi",
            str(OPENAPI_ARTIFACT),
            "--output",
            str(output),
            "--json",
        )
        assert result.returncode == 0, result.stderr
    assert first.read_bytes() == second.read_bytes()

    registry = json.loads(first.read_text(encoding="utf-8"))
    endpoints = registry["endpoints"]
    assert registry["endpoint_count"] == len(endpoints) >= 2
    assert registry["endpoint_count"] == registry["orchestrator_count"] + registry["dashboard_count"]
    by_path = {(e["origin"], e["path"]) for e in endpoints}
    assert ("dashboard-bff", "/api/streams/[team_id]") in by_path
    assert ("orchestrator", "/system/logs/{container}") in by_path
    for endpoint in endpoints:
        assert endpoint["media_types"], endpoint
        assert endpoint["derivations"], endpoint


def test_stream_registry_check_detects_tampered_copy(tmp_path: Path) -> None:
    tampered = tmp_path / "stream-registry.json"
    result = _run(
        str(STREAM_SCRIPT),
        "--write",
        "--openapi",
        str(OPENAPI_ARTIFACT),
        "--output",
        str(tampered),
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(tampered.read_text(encoding="utf-8"))
    data["endpoints"] = data["endpoints"][:-1]
    tampered.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    result = _run(
        str(STREAM_SCRIPT),
        "--check",
        "--openapi",
        str(OPENAPI_ARTIFACT),
        "--output",
        str(tampered),
        "--json",
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["status"] == "fail"


def test_contract_drift_umbrella_passes_on_clean_tree() -> None:
    result = _run(str(DRIFT_SCRIPT), "--json")

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "pass"
    assert set(report["checks"]) == {"api_contract", "dashboard_bff", "stream_registry"}
    for check in report["checks"].values():
        assert check["status"] == "pass", check


def _build_synthetic_registry(tmp_path: Path, files: dict[str, str], openapi: dict | None = None) -> dict:
    scripts_dir = str(SCRIPTS)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import stream_spec_registry as stream_registry

    source_root = tmp_path / "src"
    for name, content in files.items():
        target = source_root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return stream_registry.build_registry(
        openapi or {"paths": {}},
        inventory={"routes": []},
        source_root=source_root,
        mas_root=tmp_path,
    )


def _endpoint_keys(registry: dict) -> set[tuple[str, str]]:
    return {(e["path"], e["methods"][0]) for e in registry["endpoints"]}


def test_stream_registry_detects_single_quoted_and_variable_media(tmp_path: Path) -> None:
    registry = _build_synthetic_registry(
        tmp_path,
        {
            "single.py": """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix='/single')

@router.get('/events')
async def events():
    return StreamingResponse(gen(), media_type='text/event-stream')
""",
            "variable.py": """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

NQ_MEDIA = 'application/x-ndjson'
router = APIRouter(prefix="/var")

@router.get("/events")
async def events():
    return StreamingResponse(gen(), media_type=NQ_MEDIA)
""",
            "late_prefix.py": """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(tags=["x"], prefix="/late", dependencies=[])

@router.post("/go")
async def go():
    return StreamingResponse(gen(), media_type="text/event-stream")
""",
        },
    )
    assert {
        ("/single/events", "GET"),
        ("/var/events", "GET"),
        ("/late/go", "POST"),
    } <= _endpoint_keys(registry)
    var_endpoint = next(e for e in registry["endpoints"] if e["path"] == "/var/events")
    assert var_endpoint["media_types"] == ["application/x-ndjson"]


def test_stream_registry_detects_unknown_or_missing_media_type(tmp_path: Path) -> None:
    registry = _build_synthetic_registry(
        tmp_path,
        {
            "unknown.py": """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/unknown")

@router.get("/events")
async def events():
    return StreamingResponse(gen(), media_type=SOME_DYNAMIC_MEDIA)
""",
            "no_media.py": """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/bare")

@router.get("/events")
async def events():
    return StreamingResponse(gen())
""",
        },
    )
    assert {("/unknown/events", "GET"), ("/bare/events", "GET")} <= _endpoint_keys(registry)
    for path in ("/unknown/events", "/bare/events"):
        endpoint = next(e for e in registry["endpoints"] if e["path"] == path)
        assert endpoint["media_type"] is None, endpoint
        assert endpoint["stream_evidence"] == "StreamingResponse-no-media-type", endpoint


def test_stream_registry_detects_helper_and_include_router_shapes(tmp_path: Path) -> None:
    registry = _build_synthetic_registry(
        tmp_path,
        {
            "helpers.py": """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

def make_stream():
    return StreamingResponse(gen(), media_type="text/event-stream")

router = APIRouter(prefix="/helped")

@router.get("/before")
async def before():
    return make_stream()

@router.get("/after")
async def after():
    return make_stream()

def orphan_stream():
    return StreamingResponse(gen(), media_type="text/event-stream")
""",
            "mounted.py": """
from fastapi import APIRouter, FastAPI
from fastapi.responses import StreamingResponse

app = FastAPI()
sub = APIRouter(prefix="/sub")

@sub.get("/thing")
async def thing():
    return StreamingResponse(gen(), media_type="text/event-stream")

app.include_router(sub, prefix="/mounted")
""",
            "cross_routes.py": """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/inner")

@router.get("/thing")
async def thing():
    return StreamingResponse(gen(), media_type="text/event-stream")
""",
            "cross_main.py": """
from fastapi import FastAPI
from cross_routes import router as sub_router

app = FastAPI()
app.include_router(sub_router, prefix="/cross")
""",
            "socket.py": """
from fastapi import APIRouter

router = APIRouter(prefix="/live")

@router.websocket("/ws")
async def ws(socket):
    await socket.accept()
""",
        },
    )
    keys = _endpoint_keys(registry)
    assert {
        ("/helped/before", "GET"),
        ("/helped/after", "GET"),
        ("/mounted/sub/thing", "GET"),
        ("/cross/inner/thing", "GET"),
        ("/live/ws", "WEBSOCKET"),
    } <= keys
    # The orphan helper is not attributed to any route.
    assert not any("orphan" in path for path, _method in keys)


def test_stream_registry_detects_ndjson_jsonl_and_bare_sse_openapi(tmp_path: Path) -> None:
    openapi = {
        "paths": {
            "/ndjson": {
                "get": {
                    "responses": {"200": {"content": {"application/x-ndjson": {}}}},
                }
            },
            "/jsonl": {
                "get": {
                    "responses": {"200": {"content": {"application/jsonl": {}}}},
                }
            },
            "/sse-desc": {
                "get": {
                    "summary": "Events",
                    "description": "Pushes updates over SSE to subscribers.",
                    "responses": {"200": {"content": {"application/json": {}}}},
                }
            },
        }
    }
    registry = _build_synthetic_registry(tmp_path, {}, openapi=openapi)
    assert {
        ("/ndjson", "GET"),
        ("/jsonl", "GET"),
        ("/sse-desc", "GET"),
    } <= _endpoint_keys(registry)
    ndjson = next(e for e in registry["endpoints"] if e["path"] == "/ndjson")
    assert "application/x-ndjson" in ndjson["media_types"]
    jsonl = next(e for e in registry["endpoints"] if e["path"] == "/jsonl")
    assert "application/jsonl" in jsonl["media_types"]


def test_bff_inventory_scans_js_jsx_and_regex_literals(tmp_path: Path) -> None:
    scripts_dir = str(SCRIPTS)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import bff_spec_gen

    api_root = tmp_path / "app" / "api"
    (api_root / "plain").mkdir(parents=True)
    (api_root / "plain" / "route.js").write_text(
        "export async function GET() {}\n", encoding="utf-8"
    )
    (api_root / "jsxthing").mkdir(parents=True)
    (api_root / "jsxthing" / "route.jsx").write_text(
        "export const POST = async () => {};\n", encoding="utf-8"
    )
    (api_root / "regexed").mkdir(parents=True)
    (api_root / "regexed" / "route.ts").write_text(
        'const re = /a\\/\\/b"still-a-regex/;\nexport async function GET() {}\n',
        encoding="utf-8",
    )
    inventory = bff_spec_gen.build_inventory(api_root, mas_root=tmp_path)
    by_path = {r["path"]: r for r in inventory["routes"]}
    assert by_path["/api/plain"]["methods"] == ["GET"]
    assert by_path["/api/jsxthing"]["methods"] == ["POST"]
    assert by_path["/api/regexed"]["methods"] == ["GET"]


def test_bff_inventory_raw_fallback_warns_instead_of_empty_route(tmp_path: Path) -> None:
    scripts_dir = str(SCRIPTS)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import bff_spec_gen

    api_root = tmp_path / "app" / "api"
    (api_root / "masked").mkdir(parents=True)
    (api_root / "masked" / "route.ts").write_text(
        "const re = /export function GET(/;\n", encoding="utf-8"
    )
    inventory = bff_spec_gen.build_inventory(api_root, mas_root=tmp_path)
    route = inventory["routes"][0]
    assert route["methods"] == ["GET"]
    assert route["warning"]
    assert inventory["warnings"][0]["source"] == route["source"]


def test_provenance_int_parsing_reports_error_instead_of_raising() -> None:
    scripts_dir = str(SCRIPTS)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import check_api_contract

    errors: list[str] = []
    assert check_api_contract._provenance_int({"count": "not-a-number"}, "count", errors, "label") == -1
    assert errors and "not an integer" in errors[0]


def test_python_sdk_contract_is_not_stale() -> None:
    result = subprocess.run(
        [sys.executable, str(PYTHON_SCRIPT), "--check"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "148 models" in result.stdout
    assert "285 operations" in result.stdout
