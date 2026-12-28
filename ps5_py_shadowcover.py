#!/usr/bin/env python3
"""ShadowCover: Name und Bilder ändern (ShadowMount+ API + FTP).
Start: python ps5_py_shadowcover.py <PS5-IP> [FTP-Port, Standard 2121]"""
import base64, ftplib, io, json, pathlib, re, shutil, struct, subprocess, sys, tempfile, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if len(sys.argv) < 2: sys.exit(__doc__)
PS5 = sys.argv[1]
__version__ = "0.1.0"
FTP_PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 2121
API = f"http://{PS5}:10101"
HERE = pathlib.Path(__file__).resolve().parent
BACKUP = HERE / "backup"
IMAGES = tuple(f"{n}.{e}" for n in ("icon0", "pic0", "pic1") for e in ("png", "dds"))

def games():
    req = urllib.request.Request(API + "/api/v1/games", b"{}", {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)["games"]

def connect():
    f = ftplib.FTP()
    f.connect(PS5, FTP_PORT, timeout=30)
    f.login()
    return f

def read(f, path):
    buf = io.BytesIO()
    try: f.retrbinary("RETR " + path, buf.write)
    except ftplib.error_perm: return None
    return buf.getvalue()

def write(f, tid, path, data):
    """Sichert das Original einmalig, dann überschreibt."""
    old = read(f, path)
    if old is not None:
        dest = BACKUP / tid / path.lstrip("/")
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(old)
    f.storbinary("STOR " + path, io.BytesIO(data))

def to_dds(png, old):
    """Erzeugt eine DDS in Größe, Format und Mipmap-Zahl des Originals."""
    from PIL import Image
    h, w = struct.unpack_from("<II", old, 12)
    mips = max(1, struct.unpack_from("<I", old, 28)[0])
    fourcc = old[84:88]
    img = Image.open(io.BytesIO(png)).convert("RGBA").resize((w, h), Image.LANCZOS)
    if fourcc in (b"DXT1", b"DXT5"):
        parts = []
        for i in range(mips):
            buf = io.BytesIO()
            img.resize((max(1, w >> i), max(1, h >> i)), Image.LANCZOS).save(buf, "DDS", pixel_format=fourcc.decode())
            parts.append(buf.getvalue())
        head = bytearray(parts[0][:128])
        if mips > 1:
            head[8:12] = struct.pack("<I", struct.unpack_from("<I", head, 8)[0] | 0x20000)
            head[28:32] = struct.pack("<I", mips)
            head[108:112] = struct.pack("<I", 0x401008)
        return bytes(head) + b"".join(x[128:] for x in parts)
    dxgi = struct.unpack_from("<I", old, 128)[0] if fourcc == b"DX10" else None
    fmt = {98: "BC7_UNORM", 99: "BC7_UNORM_SRGB"}.get(dxgi)
    if not fmt:
        raise ValueError(f"DDS-Format nicht unterstützt ({fourcc}, DXGI {dxgi})")
    exe = shutil.which("texconv") or str(HERE / "texconv.exe")
    if not pathlib.Path(exe).exists():
        raise ValueError("BC7: texconv.exe neben das Skript legen")
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp) / "in.png"
        img.save(src)
        subprocess.run([exe, "-f", fmt, "-m", str(mips), "-dx10", "-y", "-o", tmp, str(src)], check=True, capture_output=True)
        return (pathlib.Path(tmp) / "in.dds").read_bytes()

def flatten(value, path=()):
    """Alle Einzelwerte der param.json als (Pfad, Wert)."""
    if isinstance(value, dict): items = value.items()
    elif isinstance(value, list): items = enumerate(value)
    else:
        yield list(path), value
        return
    for k, v in items:
        yield from flatten(v, path + (k,))

def params(tid):
    with connect() as f:
        raw = read(f, f"/user/appmeta/{tid}/param.json")
    if raw is None: return []
    return [{"path": p, "value": v if isinstance(v, str) else json.dumps(v)}
            for p, v in flatten(json.loads(raw.decode("utf-8-sig")))]

def edit_params(raw, name, changes):
    data = json.loads(raw.decode("utf-8-sig"))
    if name:
        loc = data.setdefault("localizedParameters", {"defaultLanguage": "en-US", "en-US": {}})
        for v in loc.values():
            if isinstance(v, dict): v["titleName"] = name
    for c in changes:  # Einzelfelder haben Vorrang vor dem Namen für alle Sprachen
        *parents, key = c["path"]
        node = data
        try:
            for k in parents: node = node[k]
            old = node[key]
        except (KeyError, IndexError, TypeError):
            continue  # Feld gibt es in dieser Datei nicht
        new = c["value"]
        if not isinstance(old, str):
            new = json.loads(new)
            if type(new) is not type(old):
                raise ValueError(f"{'.'.join(map(str, c['path']))}: falscher Datentyp")
        node[key] = new
    return json.dumps(data, ensure_ascii=False, indent=2).encode()

def apply(d):
    tid = d["id"]
    game = next(g for g in games() if g["title_id"] == tid)
    dirs = [f"/user/appmeta/{tid}"]
    if game.get("source_type") == "folder":
        dirs.append(game["path"].rstrip("/") + "/sce_sys")
    log = []
    with connect() as f:
        for folder in dirs:
            todo = {k: base64.b64decode(v) for k, v in d["images"].items() if k in IMAGES}
            for fn in [k for k in todo if k.endswith(".dds")]:
                if todo[fn][:4] != b"DDS ":
                    log.append(f"Fehler: {fn} ist keine DDS-Datei")
                    del todo[fn]
                    continue
                try:
                    from PIL import Image
                    buf = io.BytesIO()
                    Image.open(io.BytesIO(todo[fn])).save(buf, "PNG")
                    todo[fn[:-4] + ".png"] = buf.getvalue()
                except Exception as e:
                    log.append(f"Hinweis: PNG nicht aus {fn} erzeugt ({e}), nur DDS wird ersetzt")
            if d["name"] or d["changes"]:
                raw = read(f, folder + "/param.json")
                if not raw:
                    log.append(f"Keine param.json in {folder}")
                else:
                    try:
                        todo["param.json"] = edit_params(raw, d["name"], d["changes"])
                    except ValueError as e:
                        log.append(f"Fehler: {folder}/param.json: {e}")
            for fn in [k for k in todo if k.endswith(".png")]:
                dds = fn[:-4] + ".dds"
                if dds in todo: continue
                try:
                    old = read(f, f"{folder}/{dds}")
                    if old: todo[dds] = to_dds(todo[fn], old)
                except Exception as e:
                    log.append(f"Fehler: {folder}/{dds}: {e}")
            for fn, data in todo.items():
                try:
                    write(f, tid, f"{folder}/{fn}", data)
                    log.append(f"OK: {folder}/{fn}")
                except ftplib.all_errors as e:
                    log.append(f"Fehler: {folder}/{fn}: {e}")
    return "\n".join(log) or "Nichts zu ändern."

def restore(d):
    base = BACKUP / d["id"]
    files = [p for p in base.rglob("*") if p.is_file()]
    with connect() as f:
        for p in files:
            rel = p.relative_to(base).as_posix()
            if "/" not in rel: rel = rel.replace("__", "/")  # Backups der früheren Version
            f.storbinary("STOR /" + rel, io.BytesIO(p.read_bytes()))
    return f"{len(files)} Datei(en) wiederhergestellt."

PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>ShadowCover</title><style>
body{font-family:system-ui;background:#0d1117;color:#e6edf3;margin:0;padding:24px}
#grid{display:flex;flex-wrap:wrap;gap:12px}
.g{width:140px;background:#161b22;border:2px solid transparent;border-radius:12px;padding:8px;cursor:pointer;color:inherit}
.g.on{border-color:#3fb950}.g img{width:100%;border-radius:8px}
#ed{margin-top:24px;max-width:520px;display:none}label{display:block;margin-top:14px}
input,button.a{font:inherit;margin-top:4px}input[type=text]{width:100%;padding:8px}
button.a{padding:10px 18px;margin-right:8px}#prev img{max-width:100%;margin-top:6px;border-radius:8px}
pre{white-space:pre-wrap}</style>
<h1>ShadowCover</h1><div id="grid">Lade …</div>
<div id="ed"><h2 id="h"></h2>
<label>Neuer Name (für alle Sprachen)<input type="text" id="name"></label>
<label>Icon (512×512)<input type="file" accept="image/*,.dds" data-f="icon0.png" data-w="512" data-h="512"></label>
<label>Hintergrund (3840×2160)<input type="file" accept="image/*,.dds" data-f="pic0.png" data-w="3840" data-h="2160"></label>
<label>Startbild (3840×2160)<input type="file" accept="image/*,.dds" data-f="pic1.png" data-w="3840" data-h="2160"></label>
<div id="prev"></div>
<h3>param.json</h3>
<label><input type="checkbox" id="expert"> Gesperrte Felder freigeben (IDs, Versionen usw. – kann das Spiel unbrauchbar machen)</label>
<div id="fields"></div>
<p><button class="a" id="save">Auf PS5 speichern</button><button class="a" id="undo">Original wiederherstellen</button></p>
<pre id="log"></pre></div>
<script>
const $=s=>document.querySelector(s);let id,images={};
async function api(u,b){const r=await fetch(u,b&&{method:"POST",headers:{"X-Editor":"1"},body:JSON.stringify(b)});
 const j=await r.json();if(!r.ok)throw Error(j.error);return j}
api("/games").then(list=>{$("#grid").textContent="";for(const g of list){
 const b=document.createElement("button"),i=new Image(),t=document.createElement("div");
 b.className="g";i.src="/icon?id="+g.title_id;t.textContent=g.name||g.title_id;b.append(i,t);
 b.onclick=()=>{id=g.title_id;images={};$("#prev").textContent="";$("#log").textContent="";
  document.querySelectorAll("input").forEach(x=>x.value="");
  document.querySelectorAll(".g").forEach(x=>x.classList.toggle("on",x===b));
  $("#h").textContent=t.textContent+" ("+id+")";$("#ed").style.display="block";$("#ed").scrollIntoView();setName(g.name||"");loadFields()};
 $("#grid").append(b)}}).catch(e=>$("#grid").textContent="Fehler: "+e.message);
document.querySelectorAll("[type=file]").forEach(x=>x.onchange=async()=>{
 const file=x.files[0];if(!file)return;const png=x.dataset.f,dds=png.replace(".png",".dds");
 delete images[png];delete images[dds];
 let p=document.getElementById(png);if(!p){p=document.createElement("div");p.id=png;$("#prev").append(p)}p.textContent="";
 if(file.name.toLowerCase().endsWith(".dds")){
  const url=await new Promise(r=>{const f=new FileReader();f.onload=()=>r(f.result);f.readAsDataURL(file)});
  images[dds]=url.split(",")[1];p.textContent=dds+": "+file.name+" (wird unverändert übertragen)";return}
 const bm=await createImageBitmap(file),c=document.createElement("canvas");
 const w=c.width=+x.dataset.w,h=c.height=+x.dataset.h,s=Math.max(w/bm.width,h/bm.height);
 c.getContext("2d").drawImage(bm,(w-bm.width*s)/2,(h-bm.height*s)/2,bm.width*s,bm.height*s);
 const i=new Image();i.src=c.toDataURL("image/png");images[png]=i.src.split(",")[1];p.append(i)});
const SAFE=/titleName|defaultLanguage/;
const setName=v=>{const n=$("#name");n.value=n.defaultValue=v};
async function loadFields(){const box=$("#fields"),mine=id;box.textContent="Lade …";
 try{const list=await api("/param?id="+mine);if(mine!==id)return;box.textContent=list.length?"":"Keine param.json gefunden.";
  const get=k=>list.find(f=>f.path.join(".")===k)?.value;
  const title=get("localizedParameters."+get("localizedParameters.defaultLanguage")+".titleName");
  if(title!==undefined&&$("#name").value===$("#name").defaultValue)setName(title);
  for(const f of list){const l=document.createElement("label"),i=document.createElement("input"),n=f.path.join(".");
   l.textContent=n;i.type="text";i.value=i.defaultValue=f.value;i.path=f.path;
   i.safe=SAFE.test(n);i.readOnly=!i.safe&&!$("#expert").checked;i.style.opacity=i.readOnly?.5:1;l.append(i);box.append(l)}
 }catch(e){box.textContent="Fehler: "+e.message}}
$("#expert").onchange=e=>document.querySelectorAll("#fields input").forEach(i=>{
 i.readOnly=!i.safe&&!e.target.checked;i.style.opacity=i.readOnly?.5:1});
const changes=()=>[...document.querySelectorAll("#fields input")].filter(i=>i.value!==i.defaultValue).map(i=>({path:i.path,value:i.value}));
async function run(u,b){$("#log").textContent="Arbeite …";
 try{$("#log").textContent=(await api(u,b)).msg}catch(e){$("#log").textContent="Fehler: "+e.message}}
$("#save").onclick=async()=>{await run("/apply",{id,name:$("#name").value!==$("#name").defaultValue?$("#name").value.trim():"",images,changes:changes()});setName($("#name").value);loadFields()};
$("#undo").onclick=async()=>{await run("/restore",{id});loadFields()};
</script>
<footer style="margin-top:32px;opacity:.7;font-size:14px">ShadowCover v{VERSION} · by
<a href="https://x.com/Akut_oO" target="_blank" rel="noopener noreferrer" style="color:#58a6ff">@Akut_oO</a></footer>"""

class H(BaseHTTPRequestHandler):
    def send(self, body, ctype="application/json", code=200):
        if not isinstance(body, bytes): body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != "127.0.0.1:8765": return self.send_error(403)
        try:
            if self.path == "/": self.send(PAGE.replace("{VERSION}", __version__).encode(), "text/html; charset=utf-8")
            elif self.path == "/games": self.send(games())
            elif m := re.fullmatch(r"/param\?id=(\w+)", self.path): self.send(params(m[1]))
            elif m := re.fullmatch(r"/icon\?id=(\w+)", self.path):
                with urllib.request.urlopen(f"{API}/api/v1/games/icon?title_id={m[1]}&size=thumb", timeout=15) as r:
                    self.send(r.read(), "image/png")
            else: self.send_error(404)
        except Exception as e: self.send({"error": str(e)}, code=500)

    def do_POST(self):
        if self.headers.get("Host") != "127.0.0.1:8765" or self.headers.get("X-Editor") != "1":
            return self.send_error(403)
        try:
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if not re.fullmatch(r"\w+", d["id"]): raise ValueError("Ungültige Titel-ID")
            fn = {"/apply": apply, "/restore": restore}[self.path]
            self.send({"msg": fn(d)})
        except Exception as e: self.send({"error": str(e)}, code=500)

    def log_message(self, *a): pass

server = ThreadingHTTPServer(("127.0.0.1", 8765), H)
print("Oberfläche: http://127.0.0.1:8765")
webbrowser.open("http://127.0.0.1:8765")
server.serve_forever()
