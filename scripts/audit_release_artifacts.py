"""Audit built release artifacts for packaging hygiene."""

from __future__ import annotations

import argparse
import sys
import tarfile
import tomllib
import zipfile
from email.parser import Parser
from hashlib import sha256
from pathlib import Path

FORBIDDEN_PARTS = {
    ".cache",
    "worklist.json",
    "local-audit.json",
    "authorized-pages",
    "verified_pages",
    ".env",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".uv-cache",
    ".venv",
    "__pycache__",
    "dist",
    ".env.local",
    "htmlcov",
    "daily_update.py",
    "daily_update.zip",
    "fetch_data_wcf.py",
    "fetch_data_wcf.zip",
}

FORBIDDEN_PREFIXES = (
    ".asset-aware-mcp/",
    ".claude/",
    ".cline/",
    ".clinerules/",
    ".codex/",
    ".github/",
    "data/.uv-cache/",
    "data/exports/",
    "data/jobs/",
    "data/tables/",
    "scripts/hooks/",
)

REQUIRED_WHEEL_SUFFIXES = (
    "pharmacy_mcp/data/formulas/trusted_pk_ddi.json",
    "pharmacy_mcp/data/formulary.json",
    "pharmacy_mcp/data/tw_profiles.json",
    "pharmacy_mcp/data/tw_antibiotic_names.json",
    "pharmacy_mcp/data/tw_antibiotic_names_20261214.json",
    "pharmacy_mcp/data/antibiotic_atc.json",
    "pharmacy_mcp/data/tw_vials.json",
    "pharmacy_mcp/data/tw_vial_equivalents.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214g.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214h.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214i.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214j.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214k.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214l.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214m.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214n.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214o.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214p.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214q.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214r.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214s.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214t.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214u.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214v.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214w.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214x.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214y.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214z.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214aa.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ab.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ac.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ad.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ae.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214af.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ag.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ah.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ai.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214aj.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ak.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214al.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214am.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214an.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ao.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ap.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214aq.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ar.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214as.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214at.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214au.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214av.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214aw.json",
    "pharmacy_mcp/data/tw_profile_repeats_20261214.json",
    "pharmacy_mcp/data/tw_profile_repeats_20261214b.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214v.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214w.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214x.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214y.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214z.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214aa.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214b.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214c.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214d.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214e.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214f.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214g.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214h.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214i.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214j.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214k.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214l.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214m.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214n.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214o.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214p.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214q.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214r.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214s.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214t.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214u.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261213.json",
    "pharmacy_mcp/data/ddi_evidence.json",
    "pharmacy_mcp/data/ddi_case_reports.json",
    "pharmacy_mcp/data/ddi_scope.json",
    "pharmacy_mcp/data/ddi_batches/20261214-warfarin-inr.json",
    "pharmacy_mcp/data/ddi_batches/20261214-warfarin-trials.json",
    "pharmacy_mcp/data/ddi_batches/20261214-xanthine-arms.json",
    "pharmacy_mcp/data/ddi_batches/20261214-xanthine-trials.json",
    "pharmacy_mcp/data/ddi_batches/20261214-z01-ablation.json",
    "pharmacy_mcp/data/ddi_roles.json",
    "pharmacy_mcp/data/ddi_comparisons.json",
    "pharmacy_mcp/data/ddi_regulatory.json",
    "pharmacy_mcp/data/ddi_aciphex.json",
    "pharmacy_mcp/data/ddi_regulatory_20261214.json",
    "pharmacy_mcp/data/ddi_pk_tables.json",
    "pharmacy_mcp/data/renal_adjustments.json",
)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_NAME = "pharmacy-mcp"
ARTIFACT_STEM = "pharmacy_mcp"


def _verify_data(files: dict[str, bytes], root: Path) -> list[str]:
    """Compare package data against the staged checkout, including every addendum."""
    expected = {
        path.relative_to(root).as_posix(): path
        for path in (root / "pharmacy_mcp/data").rglob("*.json")
    }
    errors = []
    for name in sorted(expected.keys() | files.keys()):
        if (
            name not in files
            or name not in expected
            or sha256(files[name]).digest()
            != sha256(expected[name].read_bytes()).digest()
        ):
            errors.append(f"Package data mismatch: {name}")
    return errors


def main() -> int:
    """Run the artifact audit."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist_dir", type=Path, nargs="?", default=Path("dist"))
    parser.add_argument("--max-sdist-bytes", type=int, default=1_000_000)
    parser.add_argument("--max-wheel-bytes", type=int, default=500_000)
    args = parser.parse_args()

    from tw_gap_history import (
        COMPRESSED,
        LEDGER_ARCHIVE,
        LEDGERS,
        REPORTS,
        ledger_bytes,
        unpack_history,
        unpack_ledgers,
        verify,
    )

    expected_version = _expected_project_version()
    dist_dir = args.dist_dir
    sdists = sorted(dist_dir.glob("*.tar.gz"))
    wheels = sorted(dist_dir.glob("*.whl"))
    errors: list[str] = []

    if len(sdists) != 1:
        errors.append(f"expected exactly one sdist, found {len(sdists)}")
    if len(wheels) != 1:
        errors.append(f"expected exactly one wheel, found {len(wheels)}")

    import runpy

    codec = runpy.run_path(
        str(
            PROJECT_ROOT
            / "src/pharmacy_mcp/infrastructure/storage/tw_profile_archive.py"
        )
    )
    bundle = "pharmacy_mcp/data/" + codec["ARCHIVE"]
    catalogs = {"pharmacy_mcp/data/" + n for n in codec["CATALOGS"]}

    def packed_name(name):
        return name in catalogs or name.startswith(
            ("pharmacy_mcp/data/tw_profile_", "pharmacy_mcp/data/ddi_")
        )

    expected_bundle = None
    for sdist in sdists:
        expected_name = f"{ARTIFACT_STEM}-{expected_version}.tar.gz"
        if sdist.name != expected_name:
            errors.append(
                f"unexpected sdist name: {sdist.name}; expected {expected_name}"
            )
        if sdist.stat().st_size > args.max_sdist_bytes:
            errors.append(f"sdist too large: {sdist} ({sdist.stat().st_size} bytes)")
        with tarfile.open(sdist) as archive:
            names = archive.getnames()
            metadata = _read_sdist_metadata(archive, names)
            audits = f"{ARTIFACT_STEM}-{expected_version}/docs/architecture/audits/"
            # The private worklist must be reproducible without shipping it.
            for file in (
                "curation.py",
                "ddi_ablation_replay.py",
                "ddi_label_history.py",
                "tw_gap_history.py",
                "tw_completeness.py",
                "tw_profile_gaps.py",
                "tw_profile_replay.py",
                "tw_profile_verify.py",
            ):
                path = f"{ARTIFACT_STEM}-{expected_version}/scripts/{file}"
                expected = (PROJECT_ROOT / "scripts" / file).read_bytes()
                if (
                    names.count(path) != 1
                    or not (script := archive.getmember(path)).isfile()
                    or script.size != len(expected)
                    or not (source := archive.extractfile(script))
                    or source.read() != expected
                ):
                    errors.append(f"Missing or changed reconciliation script: {file}")
            ledgers = audits + LEDGER_ARCHIVE
            if names.count(ledgers) != 1 or any(audits + n in names for n in LEDGERS):
                errors.append("Missing or redundant formulation ledgers")
            else:
                member = archive.getmember(ledgers)
                if (
                    not member.isfile()
                    or not (stream := archive.extractfile(member))
                    or unpack_ledgers(stream.read())
                    != ledger_bytes(PROJECT_ROOT / "docs/architecture/audits")
                ):
                    errors.append("Invalid formulation ledgers")
            histories = [n for n in names if n.startswith(audits + "tw-gap-history-")]
            if histories != [audits + COMPRESSED] or any(
                audits + n in names for n in REPORTS
            ):
                errors.append("Missing or redundant gap history")
            else:
                archived = archive.getmember(audits + COMPRESSED)
                if not archived.isfile() or not (
                    stream := archive.extractfile(archived)
                ):
                    errors.append("Invalid history member")
                else:
                    verify(
                        unpack_history(stream.read()),
                        PROJECT_ROOT / "docs/architecture/audits",
                    )
            prefix = f"{ARTIFACT_STEM}-{expected_version}/src/"
            contents = {}
            for member in archive.getmembers():
                if member.name.startswith(
                    prefix + "pharmacy_mcp/data/"
                ) and member.name.endswith(".json"):
                    file = archive.extractfile(member) if member.isfile() else None
                    key = member.name.removeprefix(prefix)
                    if file is None or key in contents:
                        errors.append(f"Invalid sdist member: {key}")
                    else:
                        contents[key] = file.read()
            if names.count(prefix + bundle) != 1 or any(
                packed_name(n) for n in contents
            ):
                errors.append("Missing or duplicate sdist profile archive")
            else:
                profile = archive.getmember(prefix + bundle)
                stream = archive.extractfile(profile) if profile.isfile() else None
                if stream is None:
                    errors.append("Invalid profile archive member")
                else:
                    expected_bundle = stream.read()
                    contents.update(
                        {
                            "pharmacy_mcp/data/" + key: body
                            for key, body in codec["unpack"](expected_bundle).items()
                        }
                    )
            errors.extend(_verify_data(contents, PROJECT_ROOT / "src"))
        errors.extend(_forbidden_name_errors(sdist.name, names, strip_root=True))
        errors.extend(_metadata_errors(sdist.name, metadata, expected_version))

    for wheel in wheels:
        expected_prefix = f"{ARTIFACT_STEM}-{expected_version}-"
        if not wheel.name.startswith(expected_prefix):
            errors.append(
                f"unexpected wheel name: {wheel.name}; expected prefix {expected_prefix}"
            )
        if wheel.stat().st_size > args.max_wheel_bytes:
            errors.append(f"wheel too large: {wheel} ({wheel.stat().st_size} bytes)")
        with zipfile.ZipFile(wheel) as archive:
            names = archive.namelist()
            metadata = _read_wheel_metadata(archive, names)
            data_names = [
                n
                for n in names
                if n.startswith("pharmacy_mcp/data/") and n.endswith(".json")
            ]
            if len(set(data_names)) != len(data_names):
                errors.append("Duplicate wheel data")
            logical = {name: archive.read(name) for name in data_names}
            if names.count(bundle) != 1 or any(packed_name(n) for n in data_names):
                errors.append("Missing or duplicate profile archive")
            else:
                packed = archive.read(bundle)
                if packed != expected_bundle:
                    errors.append("Wheel and sdist evidence archives differ")
                logical.update(
                    {
                        "pharmacy_mcp/data/" + name: body
                        for name, body in codec["unpack"](packed).items()
                    }
                )
            errors.extend(_verify_data(logical, PROJECT_ROOT / "src"))
        errors.extend(_forbidden_name_errors(wheel.name, names, strip_root=False))
        errors.extend(_metadata_errors(wheel.name, metadata, expected_version))
        batch_dir = PROJECT_ROOT / "src/pharmacy_mcp/data/ddi_batches"
        batches = [
            p.relative_to(PROJECT_ROOT / "src").as_posix()
            for p in batch_dir.glob("*.json")
        ]
        if not batches:
            errors.append("Missing DDI evidence batches")
        for suffix in (*REQUIRED_WHEEL_SUFFIXES, *batches):
            if suffix not in logical and suffix not in names:
                errors.append(f"wheel missing required package data: {suffix}")

    if errors:
        for error in errors:
            print(f"artifact audit error: {error}", file=sys.stderr)
        return 1

    print("Release artifact audit passed")
    for artifact, limit in [
        (sdists[0], args.max_sdist_bytes),
        (wheels[0], args.max_wheel_bytes),
    ]:
        size = artifact.stat().st_size
        print(f"{artifact.name} {size}/{limit} bytes ({limit - size} available)")
    return 0


def _expected_project_version() -> str:
    """Read the package version from pyproject.toml."""
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as file:
        data = tomllib.load(file)
    return str(data["project"]["version"])


def _read_sdist_metadata(
    archive: tarfile.TarFile,
    names: list[str],
) -> dict[str, str]:
    """Read package metadata from an sdist PKG-INFO file."""
    candidates = [name for name in names if name.endswith("/PKG-INFO")]
    if len(candidates) != 1:
        return {}
    member = archive.extractfile(candidates[0])
    if member is None:
        return {}
    message = Parser().parsestr(member.read().decode("utf-8"))
    return dict(message.items())


def _read_wheel_metadata(
    archive: zipfile.ZipFile,
    names: list[str],
) -> dict[str, str]:
    """Read package metadata from a wheel METADATA file."""
    candidates = [name for name in names if name.endswith(".dist-info/METADATA")]
    if len(candidates) != 1:
        return {}
    message = Parser().parsestr(archive.read(candidates[0]).decode("utf-8"))
    return dict(message.items())


def _metadata_errors(
    artifact_name: str,
    metadata: dict[str, str],
    expected_version: str,
) -> list[str]:
    """Return package name/version metadata findings."""
    errors: list[str] = []
    if not metadata:
        return [f"{artifact_name} missing package metadata"]
    if metadata.get("Name") != PROJECT_NAME:
        errors.append(f"{artifact_name} metadata name mismatch: {metadata.get('Name')}")
    if metadata.get("Version") != expected_version:
        errors.append(
            f"{artifact_name} metadata version mismatch: "
            f"{metadata.get('Version')} != {expected_version}"
        )
    return errors


def _forbidden_name_errors(
    artifact_name: str,
    names: list[str],
    *,
    strip_root: bool,
) -> list[str]:
    """Return forbidden path findings for an archive."""
    errors: list[str] = []
    for name in names:
        normalized = name.replace("\\", "/")
        if strip_root and "/" in normalized:
            normalized = normalized.split("/", 1)[1]
        parts = set(normalized.split("/"))
        if {
            part.lower() for part in parts
        } & FORBIDDEN_PARTS or normalized.lower().endswith(
            (".db", ".sqlite", ".sqlite3", ".pdf", ".jsonl")
        ):
            errors.append(f"{artifact_name} contains forbidden path: {name}")
            continue
        if normalized.startswith(FORBIDDEN_PREFIXES):
            errors.append(f"{artifact_name} contains non-runtime asset: {name}")
    return errors


if __name__ == "__main__":
    raise SystemExit(main())
