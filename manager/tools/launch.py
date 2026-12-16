"""Frozen command-line and desktop launcher."""

import sys

if __name__ == "__main__":
    if sys.argv[1:] == ["--smoke-gui"]:
        from revival_manager.desktop import main

        raise SystemExit(main(smoke=True))
    from revival_manager.cli import main

    raise SystemExit(main())
