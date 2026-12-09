"""Run the library app: `uv run python -m library_app [--port 8765] [--no-browser]`."""

import argparse
import os
import sys
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import process_library as pl  # noqa: E402
from library_app.server import make_server  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Browse and edit library.json in the browser.")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    ap.add_argument("--verbose", action="store_true", help="log every request")
    args = ap.parse_args(argv)

    backup = pl.backup_library("pre-library-app")
    server = make_server(args.port, verbose=args.verbose)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"library app: {url}  (backed up to {os.path.relpath(backup, pl.MANUALS_ROOT)})")
    print("             Ctrl+C to stop")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nlibrary app: stopped")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
