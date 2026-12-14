"""Pack the wheel from the original JSON files supplied by the source distribution."""

import runpy
from pathlib import Path
from tempfile import TemporaryDirectory

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class ProfileWheelHook(BuildHookInterface):
    def initialize(self, version, build_data):
        if version == "editable":
            return
        root = Path(self.root) / "src/pharmacy_mcp"
        codec = runpy.run_path(
            str(root / "infrastructure/storage/tw_profile_archive.py")
        )
        self._tmp = TemporaryDirectory(prefix="pharmacy-profile-")
        output = Path(self._tmp.name) / codec["ARCHIVE"]
        output.write_bytes(codec["pack"](root / "data"))
        build_data["force_include"][str(output)] = "pharmacy_mcp/data/" + output.name

    def finalize(self, version, _build_data, _artifact_path):
        if version != "editable":
            self._tmp.cleanup()
