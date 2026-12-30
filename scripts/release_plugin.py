"""Build a deterministic, offline plugin bundle using only approved staged files."""

import json
import re
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "LICENSE",
    ".agents/plugins/marketplace.json",
    "plugins/pharmacy/.codex-plugin/plugin.json",
    "plugins/pharmacy/.claude-plugin/plugin.json",
    "plugins/pharmacy/.mcp.json",
    "plugins/pharmacy/skills/pharmacy/SKILL.md",
    "plugins/pharmacy/skills/pharmacy/references/query.md",
    "plugins/pharmacy/skills/pharmacy/references/tw-curation.md",
)


def semver(version):
    match = re.fullmatch(r"(\d+\.\d+\.\d+)(?:(a|b|rc)(\d+))?", version)
    if not match:
        raise ValueError("Unsupported release version.")
    base, pre, num = match.groups()
    labels = {"a": "alpha", "b": "beta", "rc": "rc"}
    return base + ("-" + labels[pre] + "." + num if pre else "")


def bundle(root, destination):
    version = semver(
        tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    )
    manifest = {}
    for name in FILES:
        path = root / name
        if (
            path.is_symlink()
            or path.resolve() != root.resolve() / name
            or not path.is_file()
        ):
            raise ValueError("Missing or linked plugin asset.")
        manifest[name] = path.read_bytes()
    for host in ("codex", "claude"):
        info = json.loads(manifest[f"plugins/pharmacy/.{host}-plugin/plugin.json"])
        if info["version"] != version or info["name"] != "pharmacy":
            raise ValueError("Inconsistent plugin version.")
    config = json.loads(manifest["plugins/pharmacy/.mcp.json"])["mcpServers"]
    if config != {
        "pharmacy": {
            "command": "pharmacy-mcp",
            "args": ["--transport", "stdio"],
            "env": {
                "PHARMACY_MCP_FILE_ROOTS": "",
                "PHARMACY_MCP_NHI_AUTO_DOWNLOAD": "false",
                "PHARMACY_MCP_TOOLSET": "agent",
                "PHARMACY_MCP_DEFAULT_OUTPUT_FORMAT": "json_compact",
            },
        }
    }:
        raise ValueError("Unexpected plugin command or environment.")
    target = destination / f"pharmacy-plugin-{version}.zip"
    with ZipFile(target, "x") as archive:
        for name, body in manifest.items():
            member = ZipInfo(name)
            member.external_attr = 0o100644 << 16
            archive.writestr(member, body, compress_type=ZIP_DEFLATED)
    with ZipFile(target) as archive:
        if archive.namelist() != list(FILES) or any(
            archive.read(k) != v for k, v in manifest.items()
        ):
            raise ValueError("Plugin archive mismatch.")
    return target


if __name__ == "__main__":
    import sys

    print(bundle(ROOT, Path(sys.argv[1])))
