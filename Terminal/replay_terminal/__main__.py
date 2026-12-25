"""python -m Terminal.replay_terminal [--port 8765] [--no-browser]"""
import argparse
import threading
import webbrowser

from aiohttp import web

from . import passcache
from .server import make_app


def main():
    ap = argparse.ArgumentParser(prog="replay_terminal")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")           # local only; the app has no auth
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    print("loading event catalog and folder index ...", flush=True)
    app = make_app()
    threading.Thread(target=passcache.load_for_server, daemon=True, name="indicator-warmup").start()    # load the plug-ins before the first menu, self-testing the changed ones
    url = f"http://{a.host}:{a.port}/"
    print(f"Replay Terminal ready: {url}   (Ctrl+C to stop)", flush=True)
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    web.run_app(app, host=a.host, port=a.port, print=None)


if __name__ == "__main__":
    main()
