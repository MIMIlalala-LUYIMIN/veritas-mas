import json
import threading
from urllib.request import urlopen,Request
from veritas_mas.server import Workspace


def test_health_parse_sse_and_three_report_exports():
    with Workspace(0) as srv:
        thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
        base=f"http://127.0.0.1:{srv.server_port}"
        health=json.load(urlopen(base+"/api/health"))
        assert health["ok"] and health["capabilities"]["docx"]
        demo=json.load(urlopen(base+"/api/demos"))["demos"][0]["case_bundle"]
        req=Request(base+"/api/runs",data=json.dumps({"case_bundle":demo,"offline_demo":True}).encode(),
                    headers={"Content-Type":"application/json"},method="POST")
        rid=json.load(urlopen(req))["run_id"]
        events=urlopen(base+f"/api/runs/{rid}/events").read().decode()
        assert "event: trace" in events and "report_ready" in events
        result=json.load(urlopen(base+f"/api/runs/{rid}/result"))
        assert result["status"]=="completed" and result["report"]["disclaimer"]
        for fmt in ("md","html","json"):
            out=urlopen(base+f"/api/runs/{rid}/export?format={fmt}").read().decode()
            assert "不构成法律意见" in out
        srv.shutdown();thread.join(2)
