from __future__ import annotations

import argparse
from collections.abc import Sequence

import numpy as np

from .scope import Scope
from .transport import LanTransport, UsbtmcTransport


def open_scope(args: argparse.Namespace) -> Scope:
    if args.lan:
        return Scope(LanTransport(args.host))
    if args.usb:
        return Scope(UsbtmcTransport())
    return Scope.auto(host=args.host)


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--host", default="192.168.100.2")
    g = common.add_mutually_exclusive_group()
    g.add_argument("--lan", action="store_true")
    g.add_argument("--usb", action="store_true")
    p = argparse.ArgumentParser(prog="dho804")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("idn", parents=[common])
    sub.add_parser("err", parents=[common])
    g = sub.add_parser("grab", parents=[common])
    g.add_argument("channels", type=int, nargs="+")
    g.add_argument("-o", "--output", required=True)
    s = sub.add_parser("png", parents=[common])
    s.add_argument("-o", "--output", required=True)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    scope = open_scope(args)
    if args.cmd == "idn":
        print(scope.idn())
    elif args.cmd == "err":
        print(scope.error())
    elif args.cmd == "png":
        with open(args.output, "wb") as f:
            f.write(scope.screenshot())
    else:
        scope.wait_stop()
        arrays: dict[str, np.ndarray] = {}
        for ch in args.channels:
            raw, pre = scope.raw_bytes(ch)
            arrays[f"ch{ch}"] = raw
            arrays[f"pre{ch}"] = np.array(pre)
        np.savez(args.output, **arrays)
        print("ok", args.output, scope.error())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
