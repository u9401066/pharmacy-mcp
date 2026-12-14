"""Pack the frozen gap history in the sdist and runtime profiles in both distributions."""

import runpy
from pathlib import Path
from tempfile import TemporaryDirectory

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class ProfileBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        if version == "editable":
            return
        self._tmp = TemporaryDirectory(prefix="pharmacy-profile-")
        if self.target_name == "sdist":
            import lzma

            filters = [
                {"id": lzma.FILTER_LZMA2, "preset": 6 | lzma.PRESET_EXTREME, "pb": 0}
            ]
            codec = runpy.run_path(str(Path(self.root) / "scripts/tw_gap_history.py"))
            audits = "docs/architecture/audits"
            output = Path(self._tmp.name) / codec["COMPRESSED"]
            raw = codec["history_bytes"](Path(self.root) / audits)
            output.write_bytes(lzma.compress(raw, filters=filters))
            build_data["force_include"][str(output)] = audits + "/" + output.name
            ledgers = Path(self._tmp.name) / codec["LEDGER_ARCHIVE"]
            raw = codec["ledger_bytes"](Path(self.root) / audits)
            ledgers.write_bytes(lzma.compress(raw, filters=filters))
            build_data["force_include"][str(ledgers)] = audits + "/" + ledgers.name
        root = Path(self.root) / "src/pharmacy_mcp"
        codec = runpy.run_path(
            str(root / "infrastructure/storage/tw_profile_archive.py")
        )
        output = Path(self._tmp.name) / codec["ARCHIVE"]
        output.write_bytes(codec["pack"](root / "data"))
        prefix = "src/" if self.target_name == "sdist" else ""
        build_data["force_include"][str(output)] = (
            prefix + "pharmacy_mcp/data/" + output.name
        )

    def finalize(self, version, _build_data, _artifact_path):
        if version != "editable":
            try:
                repack = runpy.run_path(
                    str(Path(self.root) / "scripts/repack_release.py")
                )
                repack["repack"](Path(_artifact_path))
            finally:
                self._tmp.cleanup()
