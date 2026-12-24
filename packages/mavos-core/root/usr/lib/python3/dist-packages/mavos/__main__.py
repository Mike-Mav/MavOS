"""Commande « mavos » : découvre les modules installés et leur délègue."""
import argparse
import importlib
import json
import pkgutil
import sys

import mavos
from mavos import core

HIDDEN = {"core", "__main__"}


def modules(only=None):
    """Modules installés exposant NAME et register(). « only » n'en charge qu'un, s'il existe."""
    found = {}
    names = [m.name for m in pkgutil.iter_modules(mavos.__path__) if m.name not in HIDDEN]
    if only in names:
        mod = importlib.import_module("mavos." + only)
        if getattr(mod, "NAME", None) == only and hasattr(mod, "register"):
            return {only: mod}
    for name in names:
        mod = importlib.import_module("mavos." + name)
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
    argv = sys.argv[1:] if argv is None else argv
    mods = modules(argv[0] if argv else None)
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
