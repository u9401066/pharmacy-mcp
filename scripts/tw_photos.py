"""Prepare and inspect a local, immutable Taiwan appearance archive."""

import argparse
import json
from pathlib import Path

from pharmacy_mcp.infrastructure.storage.photo_archive import (
    build,
    read_image,
    share,
    signature,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command, fields in [
        ("signature", ["image"]),
        ("build", ["graph", "manifest", "inbox"]),
        ("share", ["graph", "approvals", "output"]),
    ]:
        cmd = sub.add_parser(command)
        if command == "build":
            cmd.add_argument(
                "--row-files",
                action="store_true",
                help="TFDA input files are named by row number.",
            )
            cmd.add_argument(
                "--base-graph",
                type=Path,
                help="Include an earlier TFDA archive with original objects on this same snapshot.",
            )
            cmd.add_argument(
                "--index-only",
                action="store_true",
                help="Keep local signatures without a second copy of linked TFDA originals.",
            )
        for field in fields:
            cmd.add_argument(field, type=Path)
    args = parser.parse_args()
    if args.command == "signature":
        print(json.dumps({"photo": signature(read_image(args.image)).model_dump()}))
    elif args.command == "build":
        print(
            json.dumps(
                build(
                    args.graph,
                    args.manifest,
                    args.inbox,
                    index_only=args.index_only,
                    row_files=args.row_files,
                    base_graph=args.base_graph,
                )
            )
        )
    else:
        print(
            json.dumps(
                {"local_files_approved": share(args.graph, args.approvals, args.output)}
            )
        )


if __name__ == "__main__":
    main()
