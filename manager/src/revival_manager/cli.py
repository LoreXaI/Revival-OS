import argparse, json, sys
from .core import Journal, PROFILE, changes
from .service import perform, error_code


def main():
    parser = argparse.ArgumentParser(prog="revival-manager")
    sub = parser.add_subparsers(dest="command")
    for cmd in ("gui", "log", "disks", "discover"):
        sub.add_parser(cmd)
    p = sub.add_parser("releases", help="GitHub release channels")
    p.add_argument(
        "--channel",
        choices=["stable", "latest", "experimental", "archive"],
        default="stable",
    )
    p.add_argument("--kind", choices=["firmware", "manager"], default="firmware")
    p.add_argument("--offline", action="store_true")
    for option in ("tag", "asset", "destination"):
        p.add_argument("--" + option)
    p = sub.add_parser("inventory")
    for key in ("model", "address", "system", "version"):
        p.add_argument("--" + key, required=True)
    sub.add_parser("plan").add_argument("operation", choices=PROFILE["plans"])
    p = sub.add_parser("catalog")
    for key in ("demo", "offline", "preview", "download"):
        p.add_argument("--" + key, action="store_true")
    p.add_argument("--release-id")
    for key in ("verify", "capture", "simulate"):
        p = sub.add_parser(key)
        p.add_argument("source")
        if key != "verify":
            p.add_argument("output")
        if key != "capture":
            p.add_argument("--sha256", required=True)
    p = sub.add_parser("diff")
    for key in ("previous", "current"):
        p.add_argument(key, type=argparse.FileType("r"))
    from .kit import add_commands

    add_commands(sub)
    args = parser.parse_args()
    try:
        if hasattr(args, "handler"):
            result = args.handler(args)
        elif args.command in (None, "gui"):
            from .desktop import main as gui

            return gui()
        elif args.command == "log":
            result = Journal().events()
        elif args.command == "diff":
            result = {
                "invalidate": changes(json.load(args.previous), json.load(args.current))
            }
        else:
            result = perform(
                Journal(),
                args.command,
                {k: v for k, v in vars(args).items() if k != "command"},
            )
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    except Exception as exc:
        print(
            json.dumps({"error": error_code(exc), "operation": args.command}),
            file=sys.stderr,
        )
        return 1
    return 0
