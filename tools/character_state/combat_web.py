"""Serve the combat comparison workspace on loopback."""

from base64 import b64encode
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from mimetypes import guess_type
from pathlib import Path
import re
import sys
from threading import Lock, Timer
from urllib.parse import urlsplit
import webbrowser

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from compare_combat import (
    COMBAT_LEVELS, NS, ROOT, compare, comparison_parser, csv_report, display,
    loadout_ids, read_comparison_inputs, setup_from_state, steam_build, write_comparison,
)
sys.path.insert(0, str(ROOT / "tools"))
from build_pages import LOCAL_COMBAT_URL, LOCAL_DASHBOARD_QUERY, public_guide_files

SKILLS = ("Combat", *COMBAT_LEVELS)
DEFAULT_COMBAT_PORT = 8772
GUIDE_ASSETS = ROOT / "guides" / "assets"
CONTENT_POLICY = "default-src 'self'; object-src 'none'; frame-ancestors 'none'; form-action 'self'"
FILES = {
    "/": (HERE / "combat-comparison.html", "text/html; charset=utf-8"),
    "/combat-comparison.css": (HERE / "combat-comparison.css", "text/css; charset=utf-8"),
    "/combat-comparison.js": (HERE / "combat-comparison.js", "text/javascript; charset=utf-8"),
    "/guides/assets/guide.css": (GUIDE_ASSETS / "guide.css", "text/css; charset=utf-8"),
    "/guides/assets/alegreya-500-latin.woff2": (GUIDE_ASSETS / "alegreya-500-latin.woff2", "font/woff2"),
    "/guides/assets/alegreya-500-latin-ext.woff2": (GUIDE_ASSETS / "alegreya-500-latin-ext.woff2", "font/woff2"),
    "/README.md": (ROOT / "README.md", "text/plain; charset=utf-8"),
    "/tools/character_state/README.md": (HERE / "README.md", "text/plain; charset=utf-8"),
}


def guide_policy(page):
    policy = CONTENT_POLICY
    for tag in ("script", "style"):
        blocks = re.findall(rf"<{tag}>(.*?)</{tag}>", page, re.DOTALL)
        if blocks:
            hashes = [b64encode(sha256(block.encode("utf-8")).digest()).decode("ascii") for block in blocks]
            allowed = " ".join(f"'sha256-{digest}'" for digest in hashes)
            policy += f"; {tag}-src 'self' {allowed}"
    return policy


def workspace(defaults, summary, state, package):
    objects = package["Objects"]
    records = {kind: {NS + row["Id"]: row for row in objects[kind]} for kind in ("Item", "WeaponType", "AttackStance")}
    loadouts = []
    for loadout_id in loadout_ids(state):
        setup = setup_from_state(state, loadout_id)
        weapon_id = (setup["equipment"].get("Weapon") or {}).get("item")
        item = records["Item"].get(weapon_id, {})
        weapon = (item.get("Capabilities") or {}).get(NS + "Weapon") or {}
        kind = records["WeaponType"].get(weapon.get("Type"))
        if not kind:
            continue
        saved = setup["stance"]
        if not saved and setup["worn"]:
            saved = state.get("weapon_stances", {}).get(weapon["Type"])
        loadouts.append(dict(id=loadout_id, name=setup["name"], current=setup["worn"], weapon=display(item, weapon_id),
                             stances=[dict(id=stance, name=display(records["AttackStance"][stance], stance))
                                      for stance in kind["Stances"]], saved_stance=saved))
    origin = summary["origin"]
    return dict(character=summary["character"], character_id=origin["character_id"],
                save_modified_at=origin["save_modified_local"], save_sha256=origin["save_sha256"],
                game_package_sha256=origin["game_package"]["sha256"],
                game_build=steam_build(origin["game_package"]["signature"]["exe"]),
                skills=list(SKILLS), loadouts=loadouts,
                defaults=dict(skill=defaults.skill, loadout=defaults.loadout, stance=defaults.stance,
                              target=defaults.target, hours=defaults.hours, samples=defaults.samples,
                              saved_stance=defaults.saved_stance, no_prayer=defaults.no_prayer))


def run_options(defaults, selected, available):
    args = comparison_parser().parse_args([])
    args.save, args.exe, args.output = defaults.save, defaults.exe, defaults.output.resolve()
    args.top = defaults.top
    args.skill = selected.get("skill")
    args.loadout = selected.get("loadout") or None
    stance = selected.get("stance")
    args.saved_stance = stance == "saved"
    args.stance = stance if stance not in (None, "", "saved") else None
    args.target = selected.get("target", "")
    args.hours = selected.get("hours")
    args.samples = selected.get("samples")
    args.no_prayer = selected.get("no_prayer")
    if args.skill not in SKILLS or type(args.no_prayer) is not bool:
        raise ValueError("Choose a valid skill and prayer option.")
    if not isinstance(args.target, str) or len(args.target) > 160:
        raise ValueError("Enter a target name of at most 160 characters.")
    if type(args.hours) not in (int, float) or not math.isfinite(args.hours) or args.hours <= 0:
        raise ValueError("Choose a positive session length in hours.")
    if type(args.samples) is not int or args.samples < 20:
        raise ValueError("Choose at least 20 samples.")
    loadouts = available["loadouts"]
    if args.loadout:
        loadouts = [row for row in loadouts if row["id"] == args.loadout]
        if not loadouts:
            raise ValueError("That loadout is unavailable in this save. Refresh the save options.")
    if args.stance and not any(args.stance == row["id"] for loadout in loadouts for row in loadout["stances"]):
        raise ValueError("That stance is unavailable for the selected loadout.")
    return args


def cached_report(output, character_id):
    try:
        path = output / "combat.json"
        if not path.is_file():
            return None
        report = json.loads(path.read_text(encoding="utf-8"))
        if report.get("character_id") == character_id and report.get("schema_version") == 1:
            return dict(report=report, csv=csv_report(report))
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        pass
    return None


class CombatServer(ThreadingHTTPServer):
    def __init__(self, defaults):
        super().__init__(("127.0.0.1", defaults.port), CombatHandler)
        self.defaults = defaults
        self.authority = f"127.0.0.1:{self.server_port}"
        self.url = f"http://{self.authority}"
        self.run_lock = Lock()


class CombatHandler(BaseHTTPRequestHandler):
    def reply(self, body, mime, status=200, policy=CONTENT_POLICY):
        try:
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy", policy)
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            pass

    def json_reply(self, data, status=200):
        self.reply(json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8"), "application/json; charset=utf-8", status)

    def allowed(self):
        if self.headers.get("Host") != self.server.authority:
            self.json_reply({"error": "Open the local URL printed in PowerShell."}, 403)
            return False
        return True

    def load_workspace(self):
        defaults = self.server.defaults
        with self.server.run_lock:
            summary, state, package, _ = read_comparison_inputs(defaults)
            data = workspace(defaults, summary, state, package)
            data["last_result"] = cached_report(defaults.output, data["character_id"])
        return data

    def serve_guide(self, route):
        path = ROOT / route.lstrip("/")
        try:
            published, _ = public_guide_files()
        except (OSError, ValueError, KeyError):
            self.json_reply({"error": "The local guide library is unavailable."}, 503)
            return
        if path not in published or path.relative_to(ROOT).as_posix() != route[1:]:
            self.json_reply({"error": "Page not found."}, 404)
            return
        if path.suffix == ".html":
            page = path.read_text(encoding="utf-8")
            if route == "/guides/index.html":
                page = page.replace(f'href="{LOCAL_COMBAT_URL}"', 'href="/"', 1)
            self.reply(page.encode("utf-8"), "text/html; charset=utf-8", policy=guide_policy(page))
        else:
            mime = "text/javascript" if path.suffix == ".js" else guess_type(path.name)[0]
            self.reply(path.read_bytes(), mime or "application/octet-stream")

    def do_GET(self):
        if not self.allowed():
            return
        request = urlsplit(self.path)
        route = request.path
        if route in FILES:
            path, mime = FILES[route]
            if route == "/":
                try:
                    state = self.load_workspace()
                except (OSError, EOFError, ValueError, KeyError, SystemExit) as exc:
                    state = {"error": str(exc)}
                # A file-based dashboard link is marked explicitly and sends no referrer.
                state["return_to_previous"] = (
                    request.query == LOCAL_DASHBOARD_QUERY
                    and self.headers.get("Sec-Fetch-Site") == "cross-site"
                    and not self.headers.get("Referer")
                )
                # The JSON script element is inert. Escape its closing-tag delimiter too.
                boot = json.dumps(state, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
                page = path.read_text(encoding="utf-8").replace("<!-- combat-workspace-state -->", boot, 1)
                self.reply(page.encode("utf-8"), mime)
            else:
                self.reply(path.read_bytes(), mime)
        elif route.startswith("/guides/"):
            self.serve_guide(route)
        elif route == "/api/workspace":
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.json_reply({"error": "Open the local comparison page to read save options."}, 403)
                return
            try:
                self.json_reply(self.load_workspace())
            except (OSError, EOFError, ValueError, KeyError, SystemExit) as exc:
                self.json_reply({"error": str(exc)}, 422)
        else:
            self.json_reply({"error": "Page not found."}, 404)

    def do_POST(self):
        if not self.allowed():
            return
        if urlsplit(self.path).path != "/api/simulate":
            self.json_reply({"error": "Page not found."}, 404)
            return
        if self.headers.get("Origin") != self.server.url or self.headers.get_content_type() != "application/json":
            self.json_reply({"error": "Run the simulation from the local page."}, 403)
            return
        if not self.server.run_lock.acquire(blocking=False):
            self.json_reply({"error": "A local simulation is busy. Try again in a moment."}, 409)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError("Invalid simulation request size.")
            selected = json.loads(self.rfile.read(size))
            if not isinstance(selected, dict):
                raise ValueError("Invalid simulation options.")
            defaults = self.server.defaults
            summary, state, package, active = read_comparison_inputs(defaults)
            available = workspace(defaults, summary, state, package)
            if selected.get("character_id") != available["character_id"]:
                self.json_reply({"error": "The most recent save is for a different character. Refresh the save options first."}, 409)
                return
            args = run_options(defaults, selected, available)
            report = compare(summary, state, package, active, args)
            csv_text = write_comparison(report, args.output)
            self.json_reply({"report": report, "csv": csv_text, "workspace": available})
        except (OSError, EOFError, ValueError, KeyError, SystemExit) as exc:
            self.json_reply({"error": str(exc)}, 422)
        finally:
            self.server.run_lock.release()

    def log_message(self, *_):
        pass


def main():
    parser = comparison_parser()
    parser.description = __doc__
    parser.add_argument("--port", type=int, default=DEFAULT_COMBAT_PORT, help="Loopback port (default: %(default)s, or 0 for an available port)")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        server = CombatServer(args)
    except OSError as exc:
        parser.exit(1, f"Could not start the local comparison server on port {args.port}: {exc}\n"
                    "If comparison is already running, open its dashboard link. Use --port 0 to choose an available port.\n")
    with server:
        print(f"Combat comparison: {server.url}/", flush=True)
        print("Press Ctrl+C to close the local server.", flush=True)
        if not args.no_browser:
            opener = Timer(0.1, webbrowser.open, args=(server.url + "/",))
            opener.daemon = True
            opener.start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
