#!/usr/bin/env python3
"""Deterministic tests for the OSV policy and workflow contract."""

from __future__ import annotations

import datetime as dt
from functools import wraps
import importlib.util
import tempfile
import tomllib
import unittest
from unittest.mock import patch
from pathlib import Path

SCRIPT = Path(__file__).with_name("validate-osv-policy.py")
SPEC = importlib.util.spec_from_file_location("validate_osv_policy", SCRIPT)
assert SPEC and SPEC.loader
POLICY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(POLICY)
ROOT = SCRIPT.resolve().parents[2]

# Advisories retired by dependency upgrades rather than renewed. They must stay
# retired: the packages they name are gone from the lockfile, so re-listing any
# of them would make the validator fail closed as a stale exception. Each group
# is held retired by a version floor in POLICY.MINIMUM_VERSIONS.
RETIRED_EXCEPTIONS = {
    "RUSTSEC-2023-0071": ("rsa", "0.9.10"),
    "RUSTSEC-2024-0413": ("atk", "0.18.2"),
    "RUSTSEC-2024-0416": ("atk-sys", "0.18.2"),
    "RUSTSEC-2024-0412": ("gdk", "0.18.2"),
    "RUSTSEC-2024-0418": ("gdk-sys", "0.18.2"),
    "RUSTSEC-2024-0411": ("gdkwayland-sys", "0.18.2"),
    "RUSTSEC-2024-0417": ("gdkx11", "0.18.2"),
    "RUSTSEC-2024-0414": ("gdkx11-sys", "0.18.2"),
    "RUSTSEC-2024-0429": ("glib", "0.18.5"),
    "RUSTSEC-2024-0415": ("gtk", "0.18.2"),
    "RUSTSEC-2024-0420": ("gtk-sys", "0.18.2"),
    "RUSTSEC-2024-0419": ("gtk3-macros", "0.18.2"),
    "RUSTSEC-2024-0370": ("proc-macro-error", "1.0.4"),
    # keyring 4 replaced the secret-service/zbus 3 credential stack with its own
    # per-platform backends, removing both packages from the graph.
    "RUSTSEC-2024-0384": ("instant", "0.1.13"),
    "RUSTSEC-2024-0388": ("derivative", "2.2.0"),
    # tauri-plugin 2.6.3 moved tauri-utils onto the "build-2" (dom_query) HTML
    # backend, removing the archived kuchikiki -> selectors -> phf_generator stack.
    "RUSTSEC-2025-0057": ("fxhash", "0.2.1"),
    "RUSTSEC-2026-0097": ("rand", "0.7.3"),
    # urlpattern 0.6 parses patterns with its own code instead of the
    # archived rust-unic stack, removing all five unic-* crates.
    "RUSTSEC-2025-0075": ("unic-char-range", "0.9.0"),
    "RUSTSEC-2025-0080": ("unic-common", "0.9.0"),
    "RUSTSEC-2025-0081": ("unic-char-property", "0.9.0"),
    "RUSTSEC-2025-0098": ("unic-ucd-version", "0.9.0"),
    "RUSTSEC-2025-0100": ("unic-ucd-ident", "0.9.0"),
}


def _resolved_packages() -> set[tuple[str, str]]:
    lock = tomllib.loads((ROOT / "Cargo.lock").read_text(encoding="utf-8"))
    return {(entry["name"], entry["version"]) for entry in lock["package"]}


def _synthetic_lock(
    directory: Path,
    *,
    drop: set[tuple[str, str]] | None = None,
    drop_names: set[str] | None = None,
    downgrade: tuple[str, str] | None = None,
) -> Path:
    """Write a name/version-only Cargo.lock so resolution can be mutated safely.

    `drop` is version-exact, for the stale-exception check, which is itself
    version-exact. `drop_names` removes a package at whatever version the
    lockfile currently resolves: a floor's *presence* requirement is about the
    name, and pinning a version here would quietly stop removing anything the
    next time the dependency moves.
    """
    lock = tomllib.loads((ROOT / "Cargo.lock").read_text(encoding="utf-8"))
    if drop_names:
        resolved = {name for name, _ in _resolved_packages()}
        missing = sorted(drop_names - resolved)
        assert not missing, f"drop_names must name resolved packages: {missing}"
    lines = ["version = 4", ""]
    for entry in lock["package"]:
        name, version = entry["name"], entry["version"]
        if drop and (name, version) in drop:
            continue
        if drop_names and name in drop_names:
            continue
        if downgrade and name == downgrade[0]:
            version = downgrade[1]
        lines += ["[[package]]", f'name = "{name}"', f'version = "{version}"', ""]
    path = directory / "Cargo.lock"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


PROBE_ID = "RUSTSEC-2098-0001"
PROBE_CONFIG = """[[IgnoredVulns]]
id = "RUSTSEC-2098-0001"
ignoreUntil = 2026-10-30
reason = "classification=unmaintained; package=probe@1.2.3; owner=Better Cloudflare security maintainers; review=.github/release_security.md#osv-exception-register; reachability=transitive fixture dependency; rationale=fixture review"
"""


def synthetic_exception(test):
    """Exercise exception lifecycle even when production has no exceptions."""
    @wraps(test)
    def run(self):
        packages = {PROBE_ID: ("probe", "1.2.3", "unmaintained")}
        reasons = {PROBE_ID: ("transitive fixture dependency", "fixture review")}
        with patch.dict(POLICY.APPROVED_EXCEPTIONS, packages), patch.dict(
            POLICY.APPROVED_JUSTIFICATIONS, reasons
        ):
            return test(self)

    return run


class OsvPolicyContractTests(unittest.TestCase):
    def test_repository_policy_is_valid(self) -> None:
        POLICY.validate_policy(
            ROOT / "osv-scanner.toml",
            [ROOT / "package-lock.json", ROOT / "Cargo.lock"],
            [ROOT / ".github/workflows/ci.yml", ROOT / ".github/workflows/security.yml"],
            today=dt.date(2026, 7, 30),
        )

    @synthetic_exception
    def test_expired_ignore_fails(self) -> None:
        source = PROBE_CONFIG
        expired = source.replace("2026-10-30", "2026-01-01", 1)
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "osv-scanner.toml"
            config.write_text(expired, encoding="utf-8")
            with self.assertRaisesRegex(POLICY.PolicyError, "repository root"):
                POLICY.validate_config(
                    config, ROOT / "Cargo.lock", today=dt.date(2026, 7, 30)
                )
            # Parse/expiry behavior is exercised without weakening the root-path
            # invariant by temporarily overriding the module's expected root.
            old_root = POLICY.REPOSITORY_ROOT
            POLICY.REPOSITORY_ROOT = Path(directory)
            try:
                with self.assertRaisesRegex(POLICY.PolicyError, "ignore expired"):
                    POLICY.validate_config(
                        config, ROOT / "Cargo.lock", today=dt.date(2026, 7, 30)
                    )
            finally:
                POLICY.REPOSITORY_ROOT = old_root

    def test_missing_config_path_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            old_root = POLICY.REPOSITORY_ROOT
            POLICY.REPOSITORY_ROOT = Path(directory)
            try:
                with self.assertRaisesRegex(POLICY.PolicyError, "does not exist"):
                    POLICY.validate_config(
                        Path(directory) / "osv-scanner.toml",
                        ROOT / "Cargo.lock",
                        today=dt.date(2026, 7, 30),
                    )
            finally:
                POLICY.REPOSITORY_ROOT = old_root

    @synthetic_exception
    def test_stale_exception_fails(self) -> None:
        """An exception naming an absent package must be removed, not tolerated."""
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "osv-scanner.toml"
            config.write_text(PROBE_CONFIG, encoding="utf-8")
            with patch.object(POLICY, "REPOSITORY_ROOT", Path(directory)):
                with self.assertRaisesRegex(POLICY.PolicyError, r"stale exception, probe@1\.2\.3 is absent"):
                    POLICY.validate_config(config, ROOT / "Cargo.lock", today=dt.date(2026, 7, 30))

    def test_retired_exceptions_are_not_reintroduced(self) -> None:
        config = (ROOT / "osv-scanner.toml").read_text(encoding="utf-8")
        register = (ROOT / ".github/release_security.md").read_text(encoding="utf-8")
        resolved = _resolved_packages()
        for advisory_id, package in RETIRED_EXCEPTIONS.items():
            with self.subTest(advisory=advisory_id):
                self.assertNotIn(advisory_id, POLICY.APPROVED_EXCEPTIONS)
                self.assertNotIn(advisory_id, POLICY.APPROVED_JUSTIFICATIONS)
                self.assertNotIn(advisory_id, config)
                self.assertNotIn(f"| `{advisory_id}` |", register)
                self.assertNotIn(package, resolved)

    def test_approved_tables_stay_in_lockstep(self) -> None:
        self.assertEqual(
            set(POLICY.APPROVED_EXCEPTIONS), set(POLICY.APPROVED_JUSTIFICATIONS)
        )

    @synthetic_exception
    def test_dropping_a_live_exception_fails(self) -> None:
        """The ID set is exact in both directions, so silent removal fails too."""
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "osv-scanner.toml"
            config.write_text("IgnoredVulns = []\n", encoding="utf-8")
            old_root = POLICY.REPOSITORY_ROOT
            POLICY.REPOSITORY_ROOT = Path(directory)
            try:
                with self.assertRaisesRegex(
                    POLICY.PolicyError,
                    r"policy ID set drifted: missing=\['RUSTSEC-2098-0001'\]",
                ):
                    POLICY.validate_config(
                        config, ROOT / "Cargo.lock", today=dt.date(2026, 7, 30)
                    )
            finally:
                POLICY.REPOSITORY_ROOT = old_root

    def test_security_floor_regression_fails(self) -> None:
        """Downgrading tauri-plugin would resurrect the fxhash/rand advisories."""
        with tempfile.TemporaryDirectory() as directory:
            lockfile = _synthetic_lock(
                Path(directory), downgrade=("tauri-plugin", "2.5.2")
            )
            with self.assertRaisesRegex(
                POLICY.PolicyError,
                r"tauri-plugin resolved below security floor 2\.6\.3",
            ):
                POLICY.validate_config(
                    ROOT / "osv-scanner.toml", lockfile, today=dt.date(2026, 7, 30)
                )

    def test_keyring_floor_regression_fails(self) -> None:
        """Downgrading keyring would resurrect the derivative/instant advisories."""
        with tempfile.TemporaryDirectory() as directory:
            lockfile = _synthetic_lock(Path(directory), downgrade=("keyring", "2.3.3"))
            with self.assertRaisesRegex(
                POLICY.PolicyError,
                r"keyring resolved below security floor 4\.1\.6",
            ):
                POLICY.validate_config(
                    ROOT / "osv-scanner.toml", lockfile, today=dt.date(2026, 7, 30)
                )

    def test_urlpattern_floor_regression_fails(self) -> None:
        """Downgrading urlpattern would resurrect the five unic advisories."""
        with tempfile.TemporaryDirectory() as directory:
            lockfile = _synthetic_lock(
                Path(directory), downgrade=("urlpattern", "0.3.0")
            )
            with self.assertRaisesRegex(
                POLICY.PolicyError,
                r"urlpattern resolved below security floor 0\.6\.0",
            ):
                POLICY.validate_config(
                    ROOT / "osv-scanner.toml", lockfile, today=dt.date(2026, 7, 30)
                )

    def test_required_package_absence_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            lockfile = _synthetic_lock(Path(directory), drop_names={"tauri-plugin"})
            with self.assertRaisesRegex(
                POLICY.PolicyError, r"required package is absent: tauri-plugin"
            ):
                POLICY.validate_config(
                    ROOT / "osv-scanner.toml", lockfile, today=dt.date(2026, 7, 30)
                )

    def test_synthetic_new_vulnerability_fails(self) -> None:
        finding = {
            "ids": ["OSV-SYNTHETIC-NEW-VULNERABILITY"],
            "reachable_fixed_versions": ["9.9.9"],
        }
        with self.assertRaisesRegex(POLICY.PolicyError, "unlisted advisory"):
            POLICY.validate_findings(set(POLICY.APPROVED_EXCEPTIONS), [finding])

    def test_unlisted_informational_advisory_fails(self) -> None:
        finding = {"ids": ["RUSTSEC-2099-0001"], "reachable_fixed_versions": []}
        with self.assertRaisesRegex(POLICY.PolicyError, "unlisted advisory"):
            POLICY.validate_findings(set(POLICY.APPROVED_EXCEPTIONS), [finding])

    def test_fixable_advisory_cannot_be_ignored(self) -> None:
        finding = {
            "ids": ["GHSA-7gmj-67g7-phm9"],
            "reachable_fixed_versions": ["2.11.1"],
        }
        with self.assertRaisesRegex(POLICY.PolicyError, "fixable advisory"):
            POLICY.validate_findings({"GHSA-7gmj-67g7-phm9"}, [finding])

    def test_fixable_id_cannot_enter_config(self) -> None:
        source = PROBE_CONFIG
        weakened = source.replace(
            PROBE_ID, "GHSA-7gmj-67g7-phm9", 1
        )
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "osv-scanner.toml"
            config.write_text(weakened, encoding="utf-8")
            old_root = POLICY.REPOSITORY_ROOT
            POLICY.REPOSITORY_ROOT = Path(directory)
            try:
                with self.assertRaisesRegex(POLICY.PolicyError, "fixable advisory"):
                    POLICY.validate_config(
                        config, ROOT / "Cargo.lock", today=dt.date(2026, 7, 30)
                    )
            finally:
                POLICY.REPOSITORY_ROOT = old_root

    def test_workflow_missing_config_argument_fails(self) -> None:
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        weakened = workflow.replace("--config=./osv-scanner.toml", "", 1)
        with self.assertRaisesRegex(POLICY.PolicyError, "must pass"):
            POLICY.validate_workflow_text("ci.yml", weakened)

    def test_commented_scanner_argument_does_not_count(self) -> None:
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        argument = "--lockfile=./Cargo.lock"
        scanner_position = workflow.index(POLICY.OSV_IMAGE)
        weakened = (
            workflow[:scanner_position]
            + workflow[scanner_position:].replace(
                f"            {argument}", f"        # {argument}", 1
            )
        )
        with self.assertRaisesRegex(POLICY.PolicyError, "scanner step must pass"):
            POLICY.validate_workflow_text("ci.yml", weakened)

    @synthetic_exception
    def test_reviewed_reason_metadata_cannot_drift(self) -> None:
        source = PROBE_CONFIG
        mutations = {
            "owner": (
                "owner=Better Cloudflare security maintainers",
                "owner=Unrelated arbitrary owner",
            ),
            "review": (
                "review=.github/release_security.md#osv-exception-register",
                "review=https://attacker.invalid/review/2099-01-01",
            ),
            "rationale": (
                "rationale=fixture review",
                "rationale=generic placeholder rationale",
            ),
            "reachability": (
                "reachability=transitive fixture dependency",
                "reachability=transitive through imaginary package",
            ),
        }
        for field, (before, after) in mutations.items():
            with self.subTest(field=field), tempfile.TemporaryDirectory() as directory:
                config = Path(directory) / "osv-scanner.toml"
                config.write_text(source.replace(before, after, 1), encoding="utf-8")
                old_root = POLICY.REPOSITORY_ROOT
                POLICY.REPOSITORY_ROOT = Path(directory)
                try:
                    with self.assertRaisesRegex(
                        POLICY.PolicyError, "reviewed reason metadata drifted"
                    ):
                        POLICY.validate_config(
                            config, ROOT / "Cargo.lock", today=dt.date(2026, 7, 30)
                        )
                finally:
                    POLICY.REPOSITORY_ROOT = old_root

    def test_critical_workflow_steps_cannot_be_conditional(self) -> None:
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        scanner = f"uses: {POLICY.OSV_IMAGE}"
        scanner_disabled = workflow.replace(
            scanner, f"if: false\n        {scanner}", 1
        )
        with self.assertRaisesRegex(POLICY.PolicyError, "must be unconditional"):
            POLICY.validate_workflow_text("ci.yml", scanner_disabled)

        validator = (
            "run: >-\n"
            "          python3 .github/scripts/validate-osv-policy.py"
        )
        validator_disabled = workflow.replace(
            validator, f"if: false\n        {validator}", 1
        )
        with self.assertRaisesRegex(POLICY.PolicyError, "must be unconditional"):
            POLICY.validate_workflow_text("ci.yml", validator_disabled)

        quoted_if = workflow.replace(
            scanner,
            f'"if": github.event_name == \'push\'\n        {scanner}',
            1,
        )
        with self.assertRaisesRegex(POLICY.PolicyError, "must be unconditional"):
            POLICY.validate_workflow_text("ci.yml", quoted_if)

    def test_scanner_image_must_be_an_active_uses_value(self) -> None:
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        active = f"uses: {POLICY.OSV_IMAGE}"
        bypass = workflow.replace(
            active,
            "uses: actions/checkout@"
            "3d3c42e5aac5ba805825da76410c181273ba90b1\n"
            f"        # {active}",
            1,
        )
        with self.assertRaisesRegex(POLICY.PolicyError, "actively use"):
            POLICY.validate_workflow_text("ci.yml", bypass)

    def test_validator_command_must_be_active(self) -> None:
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        command = "python3 .github/scripts/validate-osv-policy.py"
        bypass = workflow.replace(command, f"true\n          # {command}", 1)
        with self.assertRaisesRegex(POLICY.PolicyError, "actively run"):
            POLICY.validate_workflow_text("ci.yml", bypass)

    def test_osv_job_condition_cannot_drift(self) -> None:
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        ci_disabled = ci.replace(
            "  release_contract:\n",
            "  release_contract:\n    if: false\n",
            1,
        )
        with self.assertRaisesRegex(POLICY.PolicyError, "job condition drifted"):
            POLICY.validate_workflow_text("ci.yml", ci_disabled)

        security = (ROOT / ".github/workflows/security.yml").read_text(
            encoding="utf-8"
        )
        security_disabled = security.replace(
            "if: github.event_name != 'pull_request'", "if: false", 1
        )
        with self.assertRaisesRegex(POLICY.PolicyError, "job condition drifted"):
            POLICY.validate_workflow_text("security.yml", security_disabled)

    def test_continue_on_error_is_forbidden(self) -> None:
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        with self.assertRaisesRegex(POLICY.PolicyError, "continue-on-error"):
            POLICY.validate_workflow_text(
                "ci.yml", workflow + "\n      continue-on-error: true\n"
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
