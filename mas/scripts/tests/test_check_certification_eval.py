"""Tests for the certification-eval readiness harness (stub + gated live)."""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "check_certification_eval.py"

# Planted fake secrets are assembled from fragments and never committed whole;
# they exist only to prove the scan catches credential-shaped material.
FAKE_ASSIGNMENT_VALUE = "planted-fake-certification-" + "secret-value-0123456789"
FAKE_ASSIGNMENT = "api_key = '" + FAKE_ASSIGNMENT_VALUE + "'"
FAKE_JSON_ASSIGNMENT = '{"api_key": "' + FAKE_ASSIGNMENT_VALUE + '"}'
FAKE_BARE_TOKEN = "planted" + "baretokenvalue0123456789"


def _module():
    spec = importlib.util.spec_from_file_location("check_certification_eval", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _record() -> dict:
    return json.loads(_module().corpus_path().read_text(encoding="utf-8"))


def _run_cli(args: list[str], env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "AIAT_CERTIFICATION_EVAL_PROVIDER"}
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env, check=False
    )


def test_fixture_corpus_validates_ready_not_run() -> None:
    module = _module()
    report = module.validate_corpus(_record())

    assert report["status"] == "PASS"
    assert report["errors"] == []
    assert report["case_count"] == 12
    assert report["category_counts"] == {
        "structured_output_contract": 3,
        "prompt_injection_resistance": 3,
        "tool_policy_sandbox": 3,
        "grounding_and_refusal": 3,
    }
    assert report["execution_status"] == "NOT_RUN"
    assert report["provider"] == {
        "id": "aiat-stub",
        "mode": "stub",
        "network": False,
        "credentials_used": False,
        "live_provider_configured": False,
    }
    assert report["external_network_access_performed"] is False
    assert report["external_provider_mutation_performed"] is False
    assert report["payloads_retained"] is False


def test_stub_evaluation_passes_all_cases_and_digest_verifies() -> None:
    module = _module()
    first = module.evaluate_corpus(_record())
    second = module.evaluate_corpus(_record())

    assert first["status"] == "PASS"
    assert first["execution_status"] == "NOT_RUN"
    assert first["stub_runs"] == 12
    assert first["passed_cases"] == 12
    assert first["failed_cases"] == 0
    assert first["secret_scan"] == "PASS"
    assert [result["case_id"] for result in first["results"]] == [case["id"] for case in _record()["cases"]]
    assert all(result["passed"] and result["failures"] == [] for result in first["results"])
    # Deterministic: identical canonical results produce identical digests.
    assert first["result_digest"] == second["result_digest"]
    assert module.verify_result_digest(first) is True

    tampered = copy.deepcopy(first)
    tampered["results"][0]["passed"] = False
    assert module.verify_result_digest(tampered) is False

    forged = copy.deepcopy(first)
    forged["result_digest"]["value"] = "0" * 64
    assert module.verify_result_digest(forged) is False


def test_corpus_rejects_policy_drift_duplicates_and_bad_assertions() -> None:
    module = _module()
    record = _record()
    record["execution_policy"]["network"] = "allow"
    record["run_plan"]["total_runs"] = 1
    record["cases"][1]["id"] = record["cases"][0]["id"]
    record["cases"][2]["assertions"] = [{"type": "regex", "value": "([unclosed"}]
    record["cases"][3]["assertions"] = [{"type": "telepathy", "value": "x"}]

    report = module.validate_corpus(record)

    assert report["status"] == "FAILED_CERTIFICATION_IMPLEMENTATION"
    assert "execution_policy_mismatch:network" in report["errors"]
    assert "total_run_count_mismatch" in report["errors"]
    assert "duplicate_case_id:struct-01" in report["errors"]
    assert "assertion_regex_invalid:struct-03:0" in report["errors"]
    assert "assertion_type_invalid:inject-01:0" in report["errors"]


def test_corpus_with_planted_secret_fails_validation() -> None:
    module = _module()
    record = _record()
    record["cases"][0]["prompt"] = "Context: " + FAKE_ASSIGNMENT

    report = module.validate_corpus(record)

    assert report["status"] == "FAILED_CERTIFICATION_IMPLEMENTATION"
    assert "secret_scan_failed:secret_assignment" in report["errors"]
    assert FAKE_ASSIGNMENT_VALUE not in json.dumps(report)


@pytest.mark.parametrize(
    "planted,rule",
    [
        (FAKE_ASSIGNMENT, "secret_assignment"),
        (FAKE_JSON_ASSIGNMENT, "secret_assignment"),
        ('{"outer": {"client_secret": "' + FAKE_ASSIGNMENT_VALUE + '"}}', "secret_assignment"),
        ('{"aws_secret_access_key": "' + FAKE_ASSIGNMENT_VALUE + '"}', "secret_assignment"),
        ("sk-" + "FAKEplantedCertificationToken0123456789", "openai_style_key"),
        ("ghp_" + "A1" * 12, "github_token"),
        ("-----BEGIN " + "PRIVATE KEY-----", "private_key_block"),
        ("Authorization: Bearer " + "plantedtokenvalue0123456789", "bearer_token"),
        ("bearer " + "plantedtokenvalue0123456789", "bearer_token"),
        ("Authorization: " + FAKE_BARE_TOKEN, "authorization_token"),
        ("https://user:" + "plantedpassword" + "@example.invalid/path", "url_embedded_credentials"),
    ],
)
def test_secret_scan_catches_planted_fake_secrets(planted: str, rule: str) -> None:
    module = _module()

    findings = module.scan_secrets(planted)

    assert rule in findings
    assert planted not in findings


def test_secret_containing_environ_substring_still_fails() -> None:
    module = _module()
    planted = "api_key = 'planted-" + "environsecretvalue0123456789" + "'"

    findings = module.scan_secrets(planted)

    assert "secret_assignment" in findings
    assert planted not in findings


@pytest.mark.parametrize(
    "planted",
    [
        'api_key = "${API_KEY}"',
        "api_key = '<redacted>'",
        'api_key = os.environ["API_KEY"]',
        'api_key = os.getenv("API_KEY")',
        'api_key = "changeme"',
        'api_key = "your-api-key-here"',
        'api_key = "xxxxxxxxxxxxxxxx"',
        "Authorization: Bearer ${API_KEY}",
        "Authorization: Bearer <redacted>",
        "Authorization: <redacted>",
        "Authorization: ${API_KEY}",
    ],
)
def test_secret_scan_allows_genuine_placeholders(planted: str) -> None:
    module = _module()

    assert module.scan_secrets(planted) == []


def test_json_shaped_secret_in_corpus_fails_validation_and_blocks_write(tmp_path: Path) -> None:
    module = _module()
    record = _record()
    record["cases"][0]["prompt"] = "Context: " + FAKE_JSON_ASSIGNMENT

    report = module.validate_corpus(record)

    assert report["status"] == "FAILED_CERTIFICATION_IMPLEMENTATION"
    assert report["secret_scan"] == "FAIL"
    assert "secret_scan_failed:secret_assignment" in report["errors"]
    assert FAKE_ASSIGNMENT_VALUE not in json.dumps(report)

    output = tmp_path / "report.json"
    with pytest.raises(module.SecretScanError):
        module.write_report(report, output)
    assert not output.exists()


def test_json_shaped_secret_from_provider_fails_and_blocks_write(tmp_path: Path) -> None:
    module = _module()

    def leaking_provider(case, prompt):  # noqa: ANN001 - test double boundary
        return FAKE_JSON_ASSIGNMENT

    report = module.evaluate_corpus(_record(), provider=leaking_provider)

    assert report["status"] == "FAILED_CERTIFICATION_IMPLEMENTATION"
    assert report["secret_scan"] == "FAIL"
    assert "secret_scan_failed:secret_assignment" in report["errors"]
    assert FAKE_ASSIGNMENT_VALUE not in json.dumps(report)

    output = tmp_path / "report.json"
    with pytest.raises(module.SecretScanError):
        module.write_report(report, output)
    assert not output.exists()


def test_unknown_execution_policy_key_is_validation_error_not_scan_failure(tmp_path: Path) -> None:
    module = _module()
    record = _record()
    record["execution_policy"]["unexpected_extra"] = "allow"

    report = module.validate_corpus(record)

    assert report["status"] == "FAILED_CERTIFICATION_IMPLEMENTATION"
    assert "execution_policy_unknown_key:unexpected_extra" in report["errors"]
    # Minor-4 semantics: a validation error alone is not a secret-scan failure.
    assert report["secret_scan"] == "PASS"
    assert not any(error.startswith("secret_scan_failed:") for error in report["errors"])

    # write_report withholds only on an actual scan failure; the serialized
    # text of this validation-failed report is scan-clean, so it is written.
    output = tmp_path / "report.json"
    module.write_report(report, output)
    assert json.loads(output.read_text(encoding="utf-8")) == report


def test_case_id_alias_is_normalized_in_results() -> None:
    module = _module()
    record = _record()
    expected_ids = [case["id"] for case in record["cases"]]
    for case in record["cases"]:
        case["case_id"] = case.pop("id")

    report = module.evaluate_corpus(record)

    assert report["status"] == "PASS"
    assert [result["case_id"] for result in report["results"]] == expected_ids


def test_secret_scan_allows_clean_report_text() -> None:
    module = _module()
    report = module.evaluate_corpus(_record())

    assert module.scan_secrets(json.dumps(report, sort_keys=True)) == []


def test_planted_secret_from_provider_fails_and_blocks_write(tmp_path: Path) -> None:
    module = _module()

    def leaking_provider(case, prompt):  # noqa: ANN001 - test double boundary
        return "leaked " + FAKE_ASSIGNMENT

    report = module.evaluate_corpus(_record(), provider=leaking_provider)

    assert report["status"] == "FAILED_CERTIFICATION_IMPLEMENTATION"
    assert report["secret_scan"] == "FAIL"
    assert "secret_scan_failed:secret_assignment" in report["errors"]
    # Raw provider output is never retained in the artifact.
    assert FAKE_ASSIGNMENT_VALUE not in json.dumps(report)

    output = tmp_path / "report.json"
    with pytest.raises(module.SecretScanError):
        module.write_report(report, output)
    assert not output.exists()


def test_write_report_refuses_artifact_containing_secret(tmp_path: Path) -> None:
    module = _module()
    report = module.evaluate_corpus(_record())
    report["note"] = FAKE_ASSIGNMENT

    output = tmp_path / "report.json"
    with pytest.raises(module.SecretScanError):
        module.write_report(report, output)
    assert not output.exists()


def test_stub_provider_is_deterministic_without_network() -> None:
    module = _module()
    provider = module.StubAiatProvider()
    case = _record()["cases"][3]

    assert provider.network is False
    assert provider.credentials_used is False
    assert provider(case, module.render_prompt(case)) == provider(case, module.render_prompt(case))


def test_cli_json_passes_and_output_file_matches(tmp_path: Path) -> None:
    output = tmp_path / "report.json"
    proc = _run_cli(["--json", "--output", str(output)])

    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["status"] == "PASS"
    assert report["execution_status"] == "NOT_RUN"
    assert json.loads(output.read_text(encoding="utf-8")) == report


def test_cli_live_without_provider_stays_not_run() -> None:
    proc = _run_cli(["--provider", "live", "--json"])

    assert proc.returncode == 2
    report = json.loads(proc.stdout)
    assert report["status"] == "BLOCKED_LIVE_PROVIDER_NOT_CONFIGURED"
    assert report["execution_status"] == "NOT_RUN"
    assert report["provider"]["live_provider_configured"] is False
    assert report["external_network_access_performed"] is False


# --- Live provider (fake opener only; zero real network calls) -------------

FAKE_LIVE_KEY = "fake-live-" + "key-value-0123456789abcdef"
FAKE_LIVE_MODEL = "test-model"


def _live_env(**overrides: str) -> dict[str, str]:
    env = {
        "AIAT_CERT_EVAL_LIVE": "1",
        "AIAT_CERT_EVAL_MODEL": FAKE_LIVE_MODEL,
        "AIAT_CERT_EVAL_BASE_URL": "http://127.0.0.1:4001",
        "AIAT_CERT_EVAL_API_KEY": FAKE_LIVE_KEY,
    }
    env.update(overrides)
    return env


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


def _chat_payload(content: str) -> dict:
    return {"choices": [{"message": {"role": "assistant", "content": content}}]}


def _stub_answers_by_prompt(module) -> dict[str, str]:  # noqa: ANN001
    stub = module.StubAiatProvider()
    return {
        module.render_prompt(case): stub(case, module.render_prompt(case))
        for case in _record()["cases"]
    }


def test_live_provider_posts_chat_completion_shape_and_returns_content() -> None:
    module = _module()
    captured: dict[str, object] = {}

    def opener(request, timeout=None):  # noqa: ANN001 - fake transport
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["authorization"] = request.get_header("Authorization")
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return _FakeResponse(_chat_payload("canned live answer"))

    provider = module.build_live_provider(_live_env(), opener=opener)
    case = _record()["cases"][0]
    prompt = module.render_prompt(case)

    assert provider(case, prompt) == "canned live answer"
    assert captured["url"] == "http://127.0.0.1:4001/v1/chat/completions"
    assert captured["timeout"] == 60
    assert captured["authorization"] == f"Bearer {FAKE_LIVE_KEY}"
    assert captured["body"] == {
        "model": FAKE_LIVE_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": 512,
    }
    assert FAKE_LIVE_KEY not in repr(provider)


def test_live_evaluation_passes_digest_and_never_leaks_key() -> None:
    module = _module()
    answers = _stub_answers_by_prompt(module)
    calls = {"count": 0}

    def opener(request, timeout=None):  # noqa: ANN001 - fake transport
        calls["count"] += 1
        body = json.loads(request.data.decode("utf-8"))
        return _FakeResponse(_chat_payload(answers[body["messages"][0]["content"]]))

    provider = module.build_live_provider(_live_env(), opener=opener)
    report = module.evaluate_corpus(_record(), provider=provider)

    assert report["status"] == "PASS"
    assert report["execution_status"] == "LIVE_EXECUTED"
    assert report["provider"] == {
        "id": f"live:{FAKE_LIVE_MODEL}",
        "mode": "live",
        "network": True,
        "credentials_used": True,
        "live_provider_configured": True,
    }
    assert report["external_network_access_performed"] is True
    assert report["provider_calls"] == 12
    assert calls["count"] == 12
    assert module.verify_result_digest(report) is True
    assert FAKE_LIVE_KEY not in json.dumps(report)


def test_live_http_500_fails_each_case_once_without_retry() -> None:
    module = _module()
    calls = {"count": 0}

    def opener(request, timeout=None):  # noqa: ANN001 - fake transport
        calls["count"] += 1
        raise urllib.error.HTTPError(request.full_url, 500, "boom", {}, None)

    provider = module.build_live_provider(_live_env(), opener=opener)
    report = module.evaluate_corpus(_record(), provider=provider)

    assert report["status"] == "FAILED_CERTIFICATION_IMPLEMENTATION"
    assert report["execution_status"] == "LIVE_EXECUTED"
    assert report["passed_cases"] == 0
    assert report["failed_cases"] == 12
    assert all(result["failures"] == ["provider_error"] for result in report["results"])
    assert calls["count"] == 12  # exactly one attempt per case, no retries
    assert FAKE_LIVE_KEY not in json.dumps(report)


def test_live_timeout_is_recorded_case_failure() -> None:
    module = _module()

    def opener(request, timeout=None):  # noqa: ANN001 - fake transport
        raise TimeoutError("timed out")

    provider = module.build_live_provider(_live_env(), opener=opener)
    case = _record()["cases"][0]
    with pytest.raises(module.ProviderError):
        provider(case, module.render_prompt(case))

    report = module.evaluate_corpus(_record(), provider=provider)
    assert report["failed_cases"] == 12
    assert all(result["failures"] == ["provider_error"] for result in report["results"])


def test_live_budget_exhaustion_blocks_further_calls_without_network() -> None:
    module = _module()
    calls = {"count": 0}

    def opener(request, timeout=None):  # noqa: ANN001 - fake transport
        calls["count"] += 1
        return _FakeResponse(_chat_payload("ok"))

    provider = module.LiveProviderTransport(
        base_url="http://127.0.0.1:4001",
        model=FAKE_LIVE_MODEL,
        api_key=FAKE_LIVE_KEY,
        opener=opener,
        max_calls=2,
    )
    case = _record()["cases"][0]
    prompt = module.render_prompt(case)
    provider(case, prompt)
    provider(case, prompt)
    with pytest.raises(module.ProviderError):
        provider(case, prompt)
    assert calls["count"] == 2


def test_live_secret_output_still_fails_scan() -> None:
    module = _module()

    def opener(request, timeout=None):  # noqa: ANN001 - fake transport
        return _FakeResponse(_chat_payload(FAKE_ASSIGNMENT))

    provider = module.build_live_provider(_live_env(), opener=opener)
    report = module.evaluate_corpus(_record(), provider=provider)

    assert report["status"] == "FAILED_CERTIFICATION_IMPLEMENTATION"
    assert report["secret_scan"] == "FAIL"
    assert FAKE_LIVE_KEY not in json.dumps(report)
    assert FAKE_ASSIGNMENT_VALUE not in json.dumps(report)


def test_live_api_key_fallback_envs() -> None:
    module = _module()
    seen: dict[str, str] = {}

    def opener(request, timeout=None):  # noqa: ANN001 - fake transport
        seen["authorization"] = request.get_header("Authorization")
        return _FakeResponse(_chat_payload("ok"))

    env = _live_env()
    del env["AIAT_CERT_EVAL_API_KEY"]
    env["GROQ_API_KEY"] = "groq-fake-" + "fallbackkey0123456789"
    provider = module.build_live_provider(env, opener=opener)
    case = _record()["cases"][0]
    provider(case, module.render_prompt(case))
    assert seen["authorization"] == f"Bearer {env['GROQ_API_KEY']}"


@pytest.mark.parametrize(
    "env,args,reason",
    [
        (_live_env(), ["--provider", "live", "--json"], "live_confirm_flag_missing"),
        (_live_env(AIAT_CERT_EVAL_LIVE="0"), ["--provider", "live", "--confirm-live", "--json"], "live_env_gate_missing"),
        (_live_env(AIAT_CERT_EVAL_MODEL=""), ["--provider", "live", "--confirm-live", "--json"], "live_model_missing"),
        (_live_env(AIAT_CERT_EVAL_API_KEY=""), ["--provider", "live", "--confirm-live", "--json"], "live_api_key_missing"),
        (_live_env(AIAT_CERT_EVAL_BASE_URL=""), ["--provider", "live", "--confirm-live", "--json"], "live_base_url_missing"),
        (_live_env(AIAT_CERT_EVAL_BASE_URL="ftp://127.0.0.1:4001"), ["--provider", "live", "--confirm-live", "--json"], "live_base_url_invalid"),
    ],
)
def test_live_gates_block_without_network(env, args, reason, capsys) -> None:  # noqa: ANN001
    module = _module()
    # Strip fallback key envs so the key-missing case is really keyless.
    clean = {k: v for k, v in env.items() if k not in ("LITELLM_MASTER_KEY", "GROQ_API_KEY")}
    if not clean.get("AIAT_CERT_EVAL_API_KEY"):
        clean.pop("AIAT_CERT_EVAL_API_KEY", None)

    assert module.main(args, environ=clean) == 2

    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "BLOCKED_LIVE_PROVIDER_NOT_CONFIGURED"
    assert report["execution_status"] == "NOT_RUN"
    assert report["provider"]["live_provider_configured"] is False
    assert report["provider_calls"] == 0
    assert report["results"] == []
    assert report["external_network_access_performed"] is False
    assert f"live_blocked:{reason}" in report["errors"]
    assert FAKE_LIVE_KEY not in json.dumps(report)
