"""Frozen command-line and desktop launcher."""

import sys

if __name__ == "__main__":
    if sys.argv[1:] == ["--bootstrap-sha256"]:
        import hashlib
        from revival_manager.catalog.bootstrap import PROJECT_ROOT

        print(hashlib.sha256(PROJECT_ROOT).hexdigest() if PROJECT_ROOT else "none")
        raise SystemExit(0)
    if sys.argv[1:] == ["--smoke-gui"]:
        from revival_manager.desktop import main

        raise SystemExit(main(smoke=True))
    from revival_manager.cli import main

    raise SystemExit(main())
