"""Build the data-only package from the checkout or its self-contained sdist."""

import runpy
from pathlib import Path
from tempfile import TemporaryDirectory

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

ARCHIVE = "pharmacy_evidence.v5.xz"


class EvidenceBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        if version == "editable":
            raise ValueError("Use uv sync at the repository root")
        root = Path(self.root)
        # Hatch force-includes ancestor VCS files even with an explicit include list.
        forced = build_data["force_include"]
        for path, dest in list(forced.items()):
            if dest in {".gitignore", ".hgignore"}:
                del forced[path]
        relative = "pharmacy_mcp_evidence/" + ARCHIVE
        source = root / relative
        if (root / "PKG-INFO").exists():
            if not source.is_file() or source.is_symlink():
                raise ValueError("Missing evidence in source distribution")
        else:
            if source.exists():
                raise ValueError("Unexpected generated archive in evidence project")
            project = root.parent / "src/pharmacy_mcp"
            codec = runpy.run_path(
                str(project / "infrastructure/storage/tw_profile_archive.py")
            )
            if (
                codec["ARCHIVE"] != ARCHIVE
                or self.metadata.version != codec["EVIDENCE_VERSION"]
            ):
                raise ValueError("Mismatched evidence version")
            body = codec["pack"](project / "data")
            codec["verify_payload"](self.metadata.version, body)
            self._temporary = TemporaryDirectory(prefix="pharmacy-evidence-")
            source = Path(self._temporary.name) / ARCHIVE
            source.write_bytes(body)
        build_data["force_include"][str(source)] = relative

    def finalize(self, _version, _build_data, _artifact_path):
        if hasattr(self, "_temporary"):
            self._temporary.cleanup()
