"""Standard-library CLI. Provider use is always explicit."""
import argparse
import json
import os
from pathlib import Path
from .demo_cases import CASES
from .ingest import bundle, CaseIntake, MAX_BYTES
from .llm_client import OfflineMockClient, ProviderClient
from .orchestrator import analyze, EventBus
from .reporter import export, FORMATS


def main(argv=None):
    p = argparse.ArgumentParser(prog="veritas-mas")
    sub = p.add_subparsers(dest="cmd",required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port",type=int,default=8080)
    s.add_argument("--allow-provider",action="store_true")
    d = sub.add_parser("demo")
    d.add_argument("case",choices=list(CASES)+["all"],default="F02",nargs="?")
    r = sub.add_parser("run")
    r.add_argument("input",type=Path)
    r.add_argument("--media",type=Path)
    r.add_argument("--provider",action="store_true")
    r.add_argument("--api-style",choices=["auto","responses","chat"],default="auto")
    r.add_argument("--enable-gating",action="store_true")
    for cmd in (r,d):
        cmd.add_argument("--mode",choices=["auto","limited_info","full_dossier"],default="auto")
        cmd.add_argument("--format",choices=list(FORMATS),default="md")
        cmd.add_argument("--out",type=Path)
    args = p.parse_args(argv)
    if args.cmd=="serve":
        from .server import Workspace
        with Workspace(args.port,args.allow_provider) as server:
            print(f"Local workspace: http://127.0.0.1:{server.server_port}",flush=True)
            server.serve_forever()
        return
    if args.cmd=="demo" and args.case=="all":
        if args.out or args.format!="md":
            p.error("Select one case for export")
        for key in CASES:
            main(["demo",key,"--mode",args.mode])
        return
    try:
        client=OfflineMockClient()
        media=None
        if args.cmd=="demo":
            case=bundle(CASES[args.case])
        else:
            data=json.loads(args.input.read_text(encoding="utf-8-sig"))
            if "target_segments" not in data:
                data,warnings=CaseIntake().parse(data)
                if warnings:
                    p.error("Some documents could not be read")
            case=bundle(data)
            if args.media:
                if not 0<args.media.stat().st_size<=MAX_BYTES:
                    p.error("Invalid media size")
                media=args.media.read_bytes()
            if args.provider:
                client=ProviderClient(os.environ["OPENAI_BASE_URL"],os.environ["OPENAI_MODEL"],
                                      os.getenv("OPENAI_API_KEY",""),args.api_style)
        bus=EventBus()
        report=analyze(case,args.mode,client,getattr(args,"enable_gating",False),bus,media)
        content=export(report.to_dict(),args.format,bus.events)
        if args.out:
            with args.out.open("x",encoding="utf-8") as f:
                f.write(content)
        else:
            print(content)
    except Exception:
        p.error("Check input, mode, provider settings and output path; analysis or export failed.")


if __name__=="__main__":
    main()
