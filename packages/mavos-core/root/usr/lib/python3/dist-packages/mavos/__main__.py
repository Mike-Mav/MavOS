"""Commande « mavos » : découvre les modules installés et leur délègue."""
import argparse
import importlib
import json
import pkgutil
import sys

import mavos
from mavos import core

HIDDEN = {"core", "__main__"}


def modules():
    """Modules installés exposant NAME et register()."""
    found = {}
    for m in pkgutil.iter_modules(mavos.__path__):
        if m.name in HIDDEN:
            continue
        mod = importlib.import_module("mavos." + m.name)
        if hasattr(mod, "register"):
            found[mod.NAME] = mod
    return found


def build_parser(mods):
    p = argparse.ArgumentParser(prog="mavos", description="MavOS — administration du système")
    p.add_argument("--version", action="version", version=f"MavOS tools {mavos.__version__}")
    sub = p.add_subparsers(dest="module", metavar="MODULE")
    for name in sorted(mods):
        mod = mods[name]
        sp = sub.add_parser(name, help=mod.SUMMARY, description=mod.SUMMARY)
        sp.add_argument("--json", action="store_true", dest="as_json", help="sortie JSON")
        mod.register(sp)
    return p


def main(argv=None):
    mods = modules()
    parser = build_parser(mods)
    args = parser.parse_args(argv)
    if not args.module:
        parser.print_help()
        return 0
    if not hasattr(args, "func"):
        parser.parse_args([args.module, "--help"])
    try:
        res = args.func(args)
    except core.MavosError as e:
        print(f"mavos : {e}", file=sys.stderr)
        return 1
    except PermissionError as e:
        print(f"mavos : accès refusé ({e.filename}) ; relancez avec sudo", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nInterrompu.", file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 0
    if isinstance(res, int):
        return res
    if res is not None:
        if args.as_json or not hasattr(args, "render"):
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(args.render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
