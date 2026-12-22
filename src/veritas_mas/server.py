"""Loopback workspace. Uploaded media and results live only in this process."""
import json
import re
import secrets
import threading
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,parse_qs

from . import __version__
from .demo_cases import CASES,LABELS
from .ingest import CaseIntake, bundle, capabilities, MAX_BYTES
from .llm_client import OfflineMockClient, ProviderClient, dump
from .orchestrator import analyze, route, EventBus
from .reporter import export, FORMATS
from .schemas import DISCLAIMER
from .i18n import DISCLAIMER_EN

WEB = Path(__file__).parent/"web"
if not (WEB/"index.html").exists():
    WEB = Path(__file__).resolve().parents[2]/"web"
STATIC = {"/":("index.html","text/html"),"/styles.css":("styles.css","text/css"),"/app.js":("app.js","text/javascript"),"/i18n.js":("i18n.js","text/javascript")}


class Workspace(ThreadingHTTPServer):
    def __init__(self,port=8080,allow_provider=False):
        self.runs = OrderedDict()
        self.media = OrderedDict()
        self.lock = threading.Lock()
        self.allow_provider = allow_provider
        super().__init__(("127.0.0.1",port),Handler)

    def save_media(self,cid,name,data):
        if len(data)>MAX_BYTES:
            raise ValueError("oversize media")
        token = "upload_"+secrets.token_hex(20)
        with self.lock:
            if len(self.media)>=4:
                self.media.popitem(last=False)
            self.media[token] = (cid,data)
        return token

    def start_run(self,body):
        case = bundle(body["case_bundle"])
        mode = body.get("mode","auto")
        route(case,mode)
        media = None
        if case.media_path:
            with self.lock:
                owner,media = self.media[case.media_path]
                if owner!=case.case_id:
                    raise ValueError("invalid media scope")
        offline = body.get("offline_demo",True)
        gating = body.get("enable_gating",False)
        if type(offline)!=bool or type(gating)!=bool or (not offline and not self.allow_provider):
            raise ValueError("invalid mode")
        client = OfflineMockClient() if offline else ProviderClient(**body["llm"])
        bus = EventBus(body.get("ui_language","zh"))
        with self.lock:
            if sum(b.status=="running" for b in self.runs.values())>=4:
                raise ValueError("too many active runs")
            if len(self.runs)>=20:
                old = next(k for k,v in self.runs.items() if v.status!="running")
                del self.runs[old]
            self.runs[bus.run_id] = bus
        def work():
            try:
                analyze(case,mode,client,gating,bus,media)
            except Exception:
                # analyze seals the event log without raw exception text.
                if bus.status=="running":
                    bus.finish()
        threading.Thread(target=work,daemon=True).start()
        return bus.run_id


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except (ConnectionError,TimeoutError):
            self.close_connection = True

    def reply(self,data,kind="application/json",status=200,attachment=None):
        if not isinstance(data,bytes):
            data = (dump(data) if isinstance(data,(dict,list)) else data).encode()
        self.send_response(status)
        self.send_header("Content-Type",kind+"; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if attachment:
            self.send_header("Content-Disposition",'attachment; filename="'+attachment+'"')
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        port = self.server.server_port
        local_origin = f"http://127.0.0.1:{port}" if host==f"127.0.0.1:{port}" else f"http://localhost:{port}"
        valid = host in (f"localhost:{port}",f"127.0.0.1:{port}") and origin in (None,local_origin)
        if not valid:
            self.reply({"error":"local requests only"},status=403)
        return valid

    def do_POST(self):
        if not self.local():
            return
        try:
            n = int(self.headers["Content-Length"])
            if not 0<n<=36*1024**2 or self.headers.get_content_type()!="application/json":
                raise ValueError("invalid request")
            data = json.loads(self.rfile.read(n))
            if self.path=="/api/cases/parse":
                case,warnings = CaseIntake().parse(data,self.server.save_media)
                return self.reply(dict(case_bundle=case,warnings=warnings))
            if self.path=="/api/runs":
                rid = self.server.start_run(data)
                return self.reply(dict(run_id=rid,status="running"),status=202)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
            return self.reply({"error":"请检查材料格式、文件大小、案件编号、卷宗范围或运行配置。"},status=400)
        self.reply({"error":"not found"},status=404)

    def do_GET(self):
        if not self.local():
            return
        url = urlsplit(self.path)
        if url.path in STATIC:
            name,mime = STATIC[url.path]
            return self.reply((WEB/name).read_bytes(),mime)
        if url.path=="/api/health":
            return self.reply(dict(ok=True,version=__version__,capabilities=capabilities(),
                                   allow_provider=self.server.allow_provider,disclaimer=DISCLAIMER,disclaimer_en=DISCLAIMER_EN))
        if url.path=="/api/demos":
            return self.reply(dict(demos=[dict(case_bundle=c,label=LABELS.get(k)) for k,c in CASES.items()]))
        m = re.fullmatch(r"/api/runs/(run_[0-9a-f]{32})/(events|result|export)",url.path)
        bus = self.server.runs.get(m[1]) if m else None
        if bus is None:
            return self.reply({"error":"run not found"},status=404)
        params = parse_qs(url.query)
        if m[2]=="events":
            try:
                offset = max(0,int(params.get("after_seq",["0"])[0]),int(self.headers.get("Last-Event-ID","0")))
            except ValueError:
                return self.reply({"error":"invalid cursor"},status=400)
            return self.stream(bus,offset)
        state = bus.snapshot()
        if m[2]=="result":
            return self.reply(state)
        if not state["report"]:
            return self.reply({"error":"report unavailable"},status=409)
        fmt = params.get("format",["md"])[0]
        if fmt not in FORMATS:
            return self.reply({"error":"unknown format"},status=400)
        return self.reply(export(state["report"],fmt,state["events"]),FORMATS[fmt],attachment=m[1]+"."+fmt)

    def stream(self,bus,offset):
        self.send_response(200)
        self.send_header("Content-Type","text/event-stream; charset=utf-8")
        self.send_header("Cache-Control","no-cache, no-store")
        self.send_header("Connection","close")
        self.end_headers()
        while True:
            with bus.condition:
                if len(bus.events)<=offset and bus.status=="running":
                    bus.condition.wait(10)
                batch = bus.events[offset:]
                done = bus.status!="running"
            for e in batch:
                offset = e["seq"]
                self.wfile.write(f"id: {offset}\nevent: trace\ndata: {dump(e)}\n\n".encode())
            if done:
                self.wfile.write(("event: done\ndata: "+dump(dict(run_id=bus.run_id))+"\n\n").encode())
                return
            self.wfile.write(b": heartbeat\n\n")
            self.wfile.flush()
