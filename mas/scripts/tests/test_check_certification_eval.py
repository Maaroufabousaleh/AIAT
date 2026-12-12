"""Tests for the certification-eval readiness harness (stub provider only)."""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import subprocess
import sys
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
