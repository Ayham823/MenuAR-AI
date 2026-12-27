"""Open saved MenuAR results in AR on a phone: a QR per result, served read-only.

``import-ply`` packages a point cloud (for example a COLMAP sparse export) as GLB (Android Scene
Viewer) and USDZ (iPhone AR Quick Look) with a manifest that states its true evidence class and
scale status. ``serve`` shows a QR board on the computer and phone pages for every saved level in
``evaluation/levels.json`` and every packaged model. It binds 127.0.0.1 unless ``--lan`` and an
explicit private address are given; every path carries a random session token, the session
expires, only GET/HEAD are answered and the Host header must match.
"""

import argparse
import json
import re
import secrets
import socket
import struct
from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address, ip_network
from pathlib import Path
from threading import Thread
from time import monotonic
from urllib.parse import quote, urlsplit

import segno

from ai.ar_model import glb, normalize, points_mesh, read_ply, trim_outliers, usdz

ROOT = Path(__file__).resolve().parent.parent
PORT = 8766
SCHEMA = "menuar.ar-model.v1"
IDENT = re.compile(r"[a-z0-9][a-z0-9-]{1,63}")

# Each model is labelled by what it truly is. Nothing here is a verified food reconstruction
# unless its manifest says so and cites the evidence.
CLASSES = {
    "real_reconstruction": ("إعادة بناء حقيقية", "Real reconstruction", "good"),
    "synthetic": ("اصطناعي", "Synthetic", "neutral"),
    "mock": ("نموذج تجريبي وهمي", "Mock", "warn"),
    "preview": ("معاينة", "Preview", "warn"),
}
LEVEL_CLASSES = {
    "authored": ("نتيجة مؤلفة اصطناعية", "Authored synthetic"),
    "real_reported": ("طعام حقيقي، مبلغ عنه محليًا", "Real food, reported"),
    "real_verified": ("طعام حقيقي، متحقق منه", "Real food, verified"),
    "external_replica": ("مجسمات بلاستيكية عامة", "Public replicas"),
    "inferred": ("مستنتج", "Inferred"),
    "unknown": ("غير معروف", "Unknown"),
}
SCALES = {
    "display_only": "الحجم للعرض فقط وليس الحجم الحقيقي (المقياس غير معروف)",
    "metric": "بالحجم الحقيقي من مقياس متري متحقق منه",
}


@dataclass(frozen=True, slots=True)
class Entry:
    ident: str
    title: str
    kind: str  # "model" or "level"
    label: str
    tone: str
    detail: str
    scale: str | None = None
    level: str | None = None
    files: dict[str, Path] = field(default_factory=dict)
    manifest: dict | None = None


def _sha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def package(
    ply: Path | None,
    out: Path,
    *,
    ident: str,
    title: str,
    data_class: str,
    representation: str,
    source: str,
    note: str,
    level: str | None = None,
    keep: float = 0.98,
    points: tuple[list, list, str, bytes] | None = None,
) -> dict:
    """Write <ident>.glb, <ident>.usdz and <ident>.json into ``out``; refuse to overwrite."""
    if not IDENT.fullmatch(ident) or data_class not in CLASSES:
        raise ValueError("invalid model id or class")
    if not note.strip() or not source.strip():
        raise ValueError("a model needs its source and an honest limitation note")
    out.mkdir(parents=True, exist_ok=True)
    targets = {suffix: out / f"{ident}.{suffix}" for suffix in ("glb", "usdz", "json")}
    if any(path.exists() for path in targets.values()):
        raise ValueError(f"model {ident} already exists; packages are immutable")
    if points is None:
        raw, name = ply.read_bytes(), ply.name
        cloud, colors = read_ply(raw)
    else:
        cloud, colors, name, raw = points
    count = len(cloud)
    points, colors = trim_outliers(cloud, colors, keep)
    mesh, scale = normalize(points_mesh(points, colors))
    targets["glb"].write_bytes(glb(mesh))
    targets["usdz"].write_bytes(usdz(mesh))
    manifest = {
        "schema": SCHEMA,
        "id": ident,
        "title": title,
        "class": data_class,
        "representation": representation,
        "level": level,
        "source": source,
        "note": note,
        "scale": scale,
        "input": {
            "name": name,
            "sha256": sha256(raw).hexdigest(),
            "points": count,
            "points_kept": len(points),
        },
        "files": {
            suffix: {"name": targets[suffix].name, "sha256": _sha(targets[suffix])}
            for suffix in ("glb", "usdz")
        },
    }
    targets["json"].write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", "utf-8")
    return manifest


def authored_study_points() -> tuple[list, list, str, bytes]:
    """Run the authored P03 five-view study (level L05) and return its sparse points."""
    from tempfile import TemporaryDirectory

    from backend.app import prepare
    from backend.services import Service
    from backend.spatial_study import study_snapshot
    from backend.spatial_study_demo import build

    with TemporaryDirectory(prefix="menuar-ar-authored-") as directory:
        settings, receipt, release, operator = build(
            Path(directory) / "state", "http://127.0.0.1:9"
        )
        last = max(revision["revision"] for revision in receipt["revisions"])
        body = Service(settings, prepare(settings)).read(
            operator,
            release.scope,
            lambda records: study_snapshot(records, receipt["study_id"], last),
            private=True,
        )
    tracks = json.loads(body)["tracks"]
    shades = {2: (90, 140, 200), 3: (60, 170, 170), 4: (60, 190, 120), 5: (230, 190, 60)}
    points = [tuple(track["position"]) for track in tracks]
    colors = [shades.get(len(track["view_indices"]), (200, 200, 200)) for track in tracks]
    return points, colors, f"authored-study-revision-{last}.json", body


def load_models(directory: Path | None) -> list[Entry]:
    entries = []
    if directory is None:
        return entries
    for path in sorted(directory.glob("*.json")):
        manifest = json.loads(path.read_text("utf-8"))
        if not isinstance(manifest, dict):  # other result files may hold a plain list
            continue
        if manifest.get("schema") != SCHEMA or not IDENT.fullmatch(manifest.get("id", "")):
            continue
        if manifest["class"] not in CLASSES or manifest["scale"]["status"] not in SCALES:
            raise ValueError(f"invalid class or scale in {path.name}")
        files = {}
        for suffix, record in manifest["files"].items():
            target = directory / record["name"]
            if target.parent != directory or _sha(target) != record["sha256"]:
                raise ValueError(f"{path.name}: {suffix} file does not match its recorded hash")
            files[suffix] = target
        arabic, english, tone = CLASSES[manifest["class"]]
        entries.append(
            Entry(
                manifest["id"],
                manifest["title"],
                "model",
                f"{arabic} · {english} · {manifest['representation']}",
                tone,
                manifest["note"],
                manifest["scale"]["status"],
                manifest.get("level"),
                files,
                manifest,
            )
        )
    return entries


def load_levels(models: list[Entry]) -> list[Entry]:
    from scripts.levels import load

    linked = {entry.level: entry for entry in models if entry.level}
    saved = load()
    numbers = Counter(ident.split("-")[0] for ident in saved)
    entries = []
    for ident, level in saved.items():
        # L15 and L16 are each used by two levels; those need the full ID in their address.
        number = ident.split("-")[0]
        address = number if numbers[number] == 1 else ident
        arabic, english = LEVEL_CLASSES.get(level["classification"], LEVEL_CLASSES["unknown"])
        model = linked.get(ident)
        detail = level["limitations"]
        if model is None:
            detail = "لا يوجد نموذج ثلاثي الأبعاد محفوظ لهذا المستوى. " + detail
        entries.append(
            Entry(
                address.lower() + "-level",
                level["title"],
                "level",
                f"{arabic} · {english} · {level['outcome']}",
                "good" if level["classification"] == "real_verified" else "warn",
                detail,
                level=ident,
                manifest={"model": model.ident if model else None, "metrics": level["metrics"]},
            )
        )
    return entries


def qr_svg(url: str) -> str:
    # omitsize writes a viewBox, so page styles scale the code instead of cutting its edges off.
    return segno.make(url, error="m").svg_inline(omitsize=True, dark="#111", light="#fff")


def check_host(host: str, lan: bool) -> None:
    address = ip_address(host)
    if address.is_loopback:
        return
    if not lan:
        raise ValueError("binding beyond 127.0.0.1 needs --lan")
    if address.is_unspecified or not (address.is_private or address.is_link_local):
        raise ValueError("use this computer's private Wi-Fi address (for example 192.168.x.x)")


def guess_lan_address() -> str | None:
    """Return the private address used to reach the local network, without sending packets."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.168.0.1", 9))
            address = probe.getsockname()[0]
        except OSError:
            return None
    return address if ip_address(address).is_private else None


def wsl_note(host: str) -> str | None:
    """WSL2 NAT addresses (172.16/12) are not reachable from a phone; say what to do."""
    try:
        kernel = Path("/proc/version").read_text("ascii", "ignore").lower()
    except OSError:
        return None
    if "microsoft" in kernel and ip_address(host) in ip_network("172.16.0.0/12"):
        return (
            "WSL2 NAT address detected: a phone cannot reach it. Enable mirrored networking "
            "(%UserProfile%\\.wslconfig: [wsl2] networkingMode=mirrored, then `wsl --shutdown`) "
            "or run this from Windows Python, and allow the port in Windows Firewall."
        )
    return None


CSS = """body{font-family:system-ui,sans-serif;margin:0;background:#f6f5f2;color:#1d1d1b}
main{max-width:960px;margin:auto;padding:16px}h1{font-size:1.4rem}
.card{background:#fff;border-radius:12px;padding:14px;margin:12px 0;box-shadow:0 1px 3px #0002}
.badge{display:inline-block;border-radius:999px;padding:2px 10px;font-size:.85rem;margin:2px 0}
.good{background:#d9f2e3}.warn{background:#fde8c8}.neutral{background:#e4e6ee}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}
.qr svg{width:220px;height:220px}.button{display:block;text-align:center;padding:14px;
border-radius:10px;background:#1f5f4a;color:#fff;text-decoration:none;margin:10px 0;font-size:1.1rem}
.button.alt{background:#3a4a7a}canvas{width:100%;height:320px;background:#20232a;border-radius:10px;
touch-action:none}small{color:#555}.warnbox{border-inline-start:4px solid #c77d00;padding:6px 10px;
background:#fff7ea}"""

VIEWER_JS = """const c=document.getElementById('view');const d=JSON.parse(
document.getElementById('pts').textContent);const g=c.getContext('2d');let a=0.6,b=0.35,drag=null;
function draw(){const w=c.width=c.clientWidth*devicePixelRatio,h=c.height=c.clientHeight*devicePixelRatio;
g.fillStyle='#20232a';g.fillRect(0,0,w,h);const s=Math.min(w,h)*0.42/d.r;const ca=Math.cos(a),sa=Math.sin(a),
cb=Math.cos(b),sb=Math.sin(b);const q=d.p.map((p,i)=>{const x=p[0]*ca-p[2]*sa,z=p[0]*sa+p[2]*ca;
const y=p[1]*cb-z*sb,zz=p[1]*sb+z*cb;return [w/2+x*s,h/2-y*s,zz,i]}).sort((u,v)=>u[2]-v[2]);
for(const [x,y,,i] of q){const k=d.c[i];g.fillStyle=`rgb(${k[0]},${k[1]},${k[2]})`;
g.fillRect(x-2*devicePixelRatio,y-2*devicePixelRatio,4*devicePixelRatio,4*devicePixelRatio)}}
c.addEventListener('pointerdown',e=>{drag=[e.clientX,e.clientY,a,b];c.setPointerCapture(e.pointerId)});
c.addEventListener('pointermove',e=>{if(!drag)return;a=drag[2]+(e.clientX-drag[0])/150;
b=Math.max(-1.5,Math.min(1.5,drag[3]+(e.clientY-drag[1])/150));draw()});
c.addEventListener('pointerup',()=>{drag=null});addEventListener('resize',draw);draw();"""


class Share:
    """Catalog, token and expiry for one phone AR session."""

    def __init__(self, entries: list[Entry], base: str, minutes: int, token: str | None = None):
        self.entries = {entry.ident: entry for entry in entries}
        self.token = token or secrets.token_urlsafe(18)
        self.base = base
        self.expires = monotonic() + minutes * 60
        self.previews: dict[str, str] = {}

    def url(self, path: str = "") -> str:
        return f"{self.base}/s/{self.token}/{path}"

    def expired(self) -> bool:
        return monotonic() > self.expires

    def level_qr(self, level_id: str) -> tuple[str, str] | None:
        for entry in self.entries.values():
            if entry.kind == "level" and entry.level == level_id:
                link = self.url(f"r/{entry.ident}")
                return link, qr_svg(link)
        return None

    def model_qr(self, ident: str) -> tuple[str, str] | None:
        entry = self.entries.get(ident)
        if entry is None or entry.kind != "model":
            return None
        link = self.url(f"r/{entry.ident}")
        return link, qr_svg(link)

    def preview(self, entry: Entry) -> str:
        if entry.ident not in self.previews:
            data = entry.files["glb"].read_bytes()
            length = int.from_bytes(data[12:16], "little")
            document = json.loads(data[20 : 20 + length])
            binary = data[20 + length + 8 :]
            count = document["accessors"][0]["count"]
            positions = [
                tuple(round(v, 4) for v in struct.unpack_from("<3f", binary, index * 12))
                for index in range(0, count, 6)
            ]
            offset = document["bufferViews"][1]["byteOffset"]
            colors = [
                list(binary[offset + index * 4 : offset + index * 4 + 3])
                for index in range(0, count, 6)
            ]
            radius = max(max(abs(v) for v in point) for point in positions) or 1
            centred = [(x, y - radius / 2, z) for x, y, z in positions]
            self.previews[entry.ident] = json.dumps({"p": centred, "c": colors, "r": radius})
        return self.previews[entry.ident]

    # Pages -------------------------------------------------------------------------------

    def _page(self, title: str, body: str, script: str = "") -> bytes:
        tail = f"<script>{script}</script>" if script else ""
        return (
            f'<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{escape(title)}</title><style>{CSS}</style></head><body><main>{body}</main>"
            f"{tail}</body></html>"
        ).encode()

    def board(self) -> bytes:
        cards = []
        for entry in self.entries.values():
            link = self.url(f"r/{entry.ident}")
            has_model = "glb" in entry.files or (entry.manifest or {}).get("model")
            cards.append(
                f'<div class="card"><b>{escape(entry.title)}</b><br>'
                f'<span class="badge {entry.tone}">{escape(entry.label)}</span><br>'
                f"<small>{'نموذج AR متاح' if has_model else 'لا يوجد نموذج 3D: صفحة النتيجة فقط'}"
                f'</small><div class="qr">{qr_svg(link)}</div>'
                f'<small><a href="{escape(link)}">{escape(entry.ident)}</a></small></div>'
            )
        body = (
            '<h1>MenuAR AI · نتائج على الهاتف</h1><p class="warnbox">امسح رمز QR بكاميرا الهاتف '
            "وهو على شبكة Wi-Fi نفسها. الرابط خاص بهذه الجلسة وينتهي عند إيقاف الخادم أو انتهاء "
            "المدة. لا تشارك الرابط خارج شبكتك.</p>"
            f'<div class="grid">{"".join(cards)}</div>'
        )
        return self._page("MenuAR AI phone AR", body)

    def result(self, entry: Entry) -> bytes:
        parts = [
            f"<h1>{escape(entry.title)}</h1>",
            f'<span class="badge {entry.tone}">{escape(entry.label)}</span>',
        ]
        model = entry
        if entry.kind == "level":
            linked = (entry.manifest or {}).get("model")
            model = self.entries.get(linked) if linked else None
            metrics = "".join(
                f"<li>{escape(name)}: {escape(str(value['value']))} {escape(value.get('unit', ''))}</li>"
                for name, value in (entry.manifest or {}).get("metrics", {}).items()
            )
            parts.append(f"<p>{escape(entry.detail)}</p><ul>{metrics}</ul>")
            if model is None:
                return self._page(entry.title, "".join(parts))
            parts.append(
                f"<h2>{escape(model.title)}</h2>"
                f'<span class="badge {model.tone}">{escape(model.label)}</span>'
            )
        return self._page(entry.title, "".join(parts + self._model_parts(model)), VIEWER_JS)

    def _model_parts(self, entry: Entry) -> list[str]:
        """Point preview, AR buttons and downloads for a packaged model."""
        scale = SCALES[entry.scale]
        glb_url = self.url(f"m/{entry.ident}.glb")
        usdz_url = self.url(f"m/{entry.ident}.usdz")
        intent = (
            "intent://arvr.google.com/scene-viewer/1.0?file="
            + quote(glb_url, safe="")
            + "&mode=ar_preferred&title="
            + quote(entry.title, safe="")
            + "#Intent;scheme=https;package=com.google.android.googlequicksearchbox;"
            "action=android.intent.action.VIEW;S.browser_fallback_url="
            + quote(glb_url, safe="")
            + ";end;"
        )
        return [
            f'<p class="warnbox"><b>المقياس:</b> {escape(scale)}<br><b>ملاحظة:</b> '
            f"{escape(entry.detail)}</p>",
            '<canvas id="view" aria-label="معاينة النقاط؛ اسحب للتدوير"></canvas>',
            f'<script type="application/json" id="pts">{self.preview(entry).replace("<", "\\u003c")}</script>',
            f'<a class="button" rel="ar" href="{escape(usdz_url)}">'
            '<img alt="" width="1" height="1" src="data:image/gif;base64,'
            'R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==">'
            "آيفون: افتح بالواقع المعزز (AR Quick Look)</a>",
            f'<a class="button alt" href="{escape(intent)}">أندرويد: افتح بالواقع المعزز (Scene Viewer)</a>',
            f'<p><small>تنزيل مباشر: <a href="{escape(glb_url)}">GLB</a> · '
            f'<a href="{escape(usdz_url)}">USDZ</a> · المصدر: {escape(entry.manifest["source"])}'
            "</small></p>",
        ]


class Handler(BaseHTTPRequestHandler):
    share: Share
    authority: str
    server_version = "MenuAR-phone-ar"
    sys_version = ""

    def log_message(self, *_args) -> None:
        return

    def _send(self, status: int, body: bytes, kind: str, head: bool) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
            "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def _route(self, head: bool) -> None:
        share = self.share
        missing = (404, b"not found", "text/plain; charset=utf-8", head)
        if self.headers.get_all("Host") != [self.authority] or share.expired():
            self._send(403, b"session closed or wrong address", "text/plain", head)
            return
        parts = urlsplit(self.path).path.split("/")
        if len(parts) < 3 or parts[1] != "s" or not compare_digest(parts[2], share.token):
            self._send(*missing)
            return
        rest = parts[3:]
        if rest in ([], [""]):
            self._send(200, share.board(), "text/html; charset=utf-8", head)
        elif len(rest) == 2 and rest[0] == "r" and rest[1] in share.entries:
            self._send(200, share.result(share.entries[rest[1]]), "text/html; charset=utf-8", head)
        elif len(rest) == 2 and rest[0] == "m" and "." in rest[1]:
            ident, suffix = rest[1].rsplit(".", 1)
            entry = share.entries.get(ident)
            if entry is None or suffix not in entry.files:
                self._send(*missing)
                return
            kind = {"glb": "model/gltf-binary", "usdz": "model/vnd.usdz+zip"}[suffix]
            self._send(200, entry.files[suffix].read_bytes(), kind, head)
        else:
            self._send(*missing)

    def do_GET(self) -> None:  # noqa: N802
        self._route(False)

    def do_HEAD(self) -> None:  # noqa: N802
        self._route(True)


def start(entries: list[Entry], host: str, port: int, minutes: int, lan: bool):
    """Start the share server in a background thread; return (server, share)."""
    check_host(host, lan)
    if not 1 <= minutes <= 24 * 60:
        raise ValueError("session length must be 1 minute to 24 hours")
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    bound = server.server_address[1]
    authority = f"{host}:{bound}"
    share = Share(entries, f"http://{authority}", minutes)
    server.RequestHandlerClass = type(
        "BoundHandler", (Handler,), {"share": share, "authority": authority}
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, share, thread


def catalog(models: Path | None) -> list[Entry]:
    model_entries = load_models(models)
    return load_levels(model_entries) + model_entries


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("import-ply", help="package a point cloud for phone AR")
    pack.add_argument("ply", type=Path)
    pack.add_argument("--out", type=Path, required=True)
    pack.add_argument("--id", required=True)
    pack.add_argument("--title", required=True)
    pack.add_argument("--class", dest="data_class", choices=sorted(CLASSES), required=True)
    pack.add_argument("--representation", default="sparse_points")
    pack.add_argument("--source", required=True)
    pack.add_argument("--note", required=True)
    pack.add_argument("--level")
    pack.add_argument("--keep", type=float, default=0.98)
    authored = commands.add_parser(
        "build-authored", help="package the authored P03 study (level L05) as a synthetic model"
    )
    authored.add_argument("--out", type=Path, required=True)
    serve = commands.add_parser("serve", help="QR board and phone AR pages")
    serve.add_argument("--models", type=Path)
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--lan", action="store_true", help="allow a private Wi-Fi address")
    serve.add_argument("--port", type=int, default=PORT)
    serve.add_argument("--minutes", type=int, default=120)
    args = parser.parse_args()
    try:
        if args.command == "import-ply":
            manifest = package(
                args.ply,
                args.out,
                ident=args.id,
                title=args.title,
                data_class=args.data_class,
                representation=args.representation,
                source=args.source,
                note=args.note,
                level=args.level,
                keep=args.keep,
            )
            print(json.dumps(manifest, indent=2, ensure_ascii=False))
            return
        if args.command == "build-authored":
            manifest = package(
                None,
                args.out,
                ident="l05-authored-sparse",
                title="P03 authored sparse study, 5 views (level L05)",
                data_class="synthetic",
                representation="sparse_points",
                source="python -m scripts.phone_ar build-authored (backend.spatial_study_demo)",
                note="Authored synthetic textured layers, not food. Colour = number of views "
                "supporting each point (blue 2 … gold 5). Physical scale unknown.",
                level="L05-p03-incremental-study",
                keep=1.0,
                points=authored_study_points(),
            )
            print(json.dumps(manifest, indent=2, ensure_ascii=False))
            return
        host = args.host
        if args.lan and host == "127.0.0.1":
            host = guess_lan_address() or parser.error("pass --host <this computer's Wi-Fi IP>")
        server, share, thread = start(catalog(args.models), host, args.port, args.minutes, args.lan)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Phone AR blocked. {error}\n")
    note = wsl_note(host)
    if note:
        print(f"NOTE: {note}", flush=True)
    if args.lan:
        print(
            "WARNING: reachable by any device on this Wi-Fi that has the link. Read-only, "
            f"token-guarded, ends in {args.minutes} min or on Ctrl+C. Never port-forward it.",
            flush=True,
        )
    print(f"QR board  {share.url()}", flush=True)
    try:
        thread.join()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
