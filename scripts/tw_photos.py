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
        for field in fields:
            cmd.add_argument(field, type=Path)
    args = parser.parse_args()
    if args.command == "signature":
        print(json.dumps({"photo": signature(read_image(args.image)).model_dump()}))
    elif args.command == "build":
        print(json.dumps(build(args.graph, args.manifest, args.inbox)))
    else:
        print(
            json.dumps(
                {"local_files_approved": share(args.graph, args.approvals, args.output)}
            )
        )


if __name__ == "__main__":
    main()
