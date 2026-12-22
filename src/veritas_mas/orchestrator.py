"""Per-run orchestration. No shared archive, conversation or provider state."""
import copy
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from .i18n import text, generated, localize_report
from .llm_client import OfflineMockClient
from .offline import Walkthrough
from .sandbox import ForensicToolSandbox, TRANSCRIPT, ARCHIVE, MEDIA, match
from .schemas import AnalysisReport, TraceEvent, DECISION, FINDINGS, REVIEW, SYNTHESIS, validate

STEPS = {
    "triage": ("triage_agent","初筛锚点","仅根据笔录给出初步矛盾支持分。",(),DECISION),
    "route1_context": ("context_detective","语境核查","按发言人拆分主张，核对原话和编号，列出待查实体。",TRANSCRIPT,FINDINGS),
    "route1_media": ("multimodal_specialist","视听观察","记录可观察的画面和声学特征，不据此推断真假。",MEDIA,FINDINGS),
    "route2_timeline_math": ("specialist_timeline_math","时间与金额","检索并调阅原件，复算时间或金额，传递二级线索。",ARCHIVE,FINDINGS),
    "route2_cross_record": ("specialist_cross_record","跨记录核查","按上一位专家提供的线索另查补充记录，核对原文。",ARCHIVE,FINDINGS),
    "symmetric_audit": ("symmetric_auditor","对称质证","分别审查支持和反对证据，指出过度解读。",TRANSCRIPT[1:],REVIEW),
    "synthesis": ("legal_synthesizer","综合报告","逐项列出主张、引文、问题和待调材料。只引用已读卷宗，原样复制计算记录。",(),SYNTHESIS)
}


class EventBus:
    def __init__(self, language="zh"):
        if language not in ("en", "zh"):
            raise ValueError("unsupported UI language")
        self.language = language
        self.run_id = "run_"+secrets.token_hex(16)
        self.condition = threading.Condition()
        self.events = []
        self.status = "running"
        self.report = None

    def emit(self,stage,actor,target,kind,title,summary,payload=None):
        with self.condition:
            item = TraceEvent(len(self.events)+1,datetime.now(timezone.utc).isoformat(),self.run_id,
                              stage,actor,target,kind,text(title,self.language),text(summary,self.language),
                              generated(payload,self.language) if kind=="handoff" else payload or {})
            self.events.append(item.to_dict())
            self.condition.notify_all()

    def finish(self,report=None):
        with self.condition:
            self.report = report.to_dict() if report else None
            self.status = "completed" if report else "failed"
            if report:
                self.emit("done","system","system","report_ready","整理完成","可查阅主张矩阵并导出报告。")
            else:
                self.emit("error","system","system","error","分析中止","输入、模型响应或证据引用未通过检查，未生成报告。")
            self.condition.notify_all()

    def snapshot(self):
        with self.condition:
            return dict(status=self.status,report=self.report,events=list(self.events))


def route(case, mode):
    if mode not in ("auto","limited_info","full_dossier"):
        raise ValueError("模式无效")
    if mode=="full_dossier" and not case.documents:
        raise ValueError("融合模式至少需要一份卷宗")
    return bool(case.documents) and mode!="limited_info"


def check_evidence(case,final,read,calculations):
    refs = {r.ref for r in case.target_segments+case.context_segments}
    ids = set()
    for c in final["timeline_claims"]:
        if c["claim_id"] in ids or not set(c["source_refs"])<=refs:
            raise ValueError("invalid reference")
        ids.add(c["claim_id"])
        docs = set(c["supporting_docs"]+c["contradicting_docs"])
        if not docs<=read.keys() or not set(c["math_checks"])<=set(calculations):
            raise ValueError("unobserved evidence")
        for quote in c["verbatim_quotes"]:
            d = quote["doc_id"]
            if d not in docs or not match(read[d],quote["quote"]):
                raise ValueError("unverified quote")
            quote["verified"] = True
    if any(q["target_claim_id"] not in ids for q in final["cross_exam_questions"]):
        raise ValueError("unknown claim")


def analyze(case, mode="auto", client=None, enable_gating=False, bus=None, media=None):
    bus = bus or EventBus()
    try:
        report = _run(case,mode,client or OfflineMockClient(),enable_gating,bus,media)
    except Exception:
        bus.finish()
        raise
    report = localize_report(report,bus.language)
    bus.finish(report)
    return report


def _run(case,mode,client,gating,bus,media):
    start = time.monotonic()
    full = route(case,mode)
    sandbox = ForensicToolSandbox(case,full,media)
    if full and len(sandbox.docs)!=len(case.documents):
        raise ValueError("SCOPE_VIOLATION")
    tutorial = Walkthrough(case,full) if isinstance(client,OfflineMockClient) else None
    mode_used = "complementary_route1_route2" if full else "limited_info"
    bus.emit("intake","system","context_detective" if full else "triage_agent","stage_start",
             "材料接收","笔录与外部卷宗联合核查" if full else "仅核查内部材料",{"mode":mode_used})
    clients = [client]
    findings, read, calculations = {},{},[]
    inputs = dict(title=case.title,domain=case.domain,language=case.language,
                  transcript=[r.to_dict() for r in sandbox.rows])

    def step(stage,next_actor,worker=client):
        actor,title,goal,allowed,schema = STEPS[stage]
        bus.emit(stage,actor,actor,"stage_start",title,goal)
        bus.emit(stage,actor,actor,"thought","核查任务",goal)
        observations = []
        def execute(name,args):
            if name not in allowed:
                raise ValueError("tool not allowed in this stage")
            payload = dict(tool=name,args=args)
            bus.emit(stage,actor,"sandbox_tools","tool_call",title,name,payload)
            output = sandbox.execute(name,args)
            visible = output
            if "frames" in output:
                visible = {"frames":[{k:v for k,v in f.items() if k!="jpeg"} for f in output["frames"]]}
            if name=="read_document" and "content" in output:
                read[args["doc_id"]] = output["content"]
            if name=="compute_math" and "result" in output:
                calculations.append(f"{args['expression']} = {output['result']}")
            observations.append(dict(**payload,result=visible))
            bus.emit(stage,"sandbox_tools",actor,"tool_result",name,
                     output.get("error","已返回工具观察"),observations[-1])
            return output
        prompt = dict(inputs,role=actor,task=goal,prior=dict(findings),calculations=list(calculations),
                      records_read=dict(read),output_language="English" if bus.language=="en" else "Chinese",score_rule="0=supports statement; 50=unresolved; 100=contradicts statement")
        result = worker.ask(prompt,schema,allowed,execute,
                            lambda:tutorial.run(stage,lambda name,**kw:execute(name,kw)))
        validate(result,schema)
        if allowed and stage!="route1_media" and not any("error" not in o["result"] for o in observations):
            raise ValueError("missing observations")
        if stage=="synthesis":
            check_evidence(case,result,read,calculations)
        summary = result.get("summary") or result.get("executive_summary") or result["verified_truth_case"]
        bus.emit(stage,actor,next_actor,"handoff",title,summary,result)
        return result

    gated = False
    if not full:
        triage = step("triage","context_detective")
        findings["triage"] = triage
        gated = gating and not 30<=triage["deception_support_score"]<=70
    if not gated:
        target = "specialist_timeline_math" if full else "symmetric_auditor"
        if media:
            clients.append(copy.deepcopy(client))
            clients[-1].api_calls = clients[-1].usage_missing = 0
            clients[-1].tokens = dict.fromkeys(client.tokens,0)
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(step,"route1_media",target,clients[-1])
                context = step("route1_context",target)
                findings["media"] = future.result()
                findings["context"] = context
        else:
            findings["context"] = step("route1_context",target)
        if full:
            findings["primary"] = step("route2_timeline_math","specialist_cross_record")
            findings["secondary"] = step("route2_cross_record","symmetric_auditor")
        audit = step("symmetric_audit","legal_synthesizer")
    else:
        audit = dict(verified_truth_case="未复核",verified_deception_case="未复核",
                     rejected_overclaims=["快速门控跳过核查，请补充完整复核。"],audit_balance="skipped")
    findings["audit"] = audit
    result = step("synthesis","system")
    score = result["deception_support_score"]
    assessment = dict(deception_support_score=score,truth_evidence_score=round((100-score)/10,3),
                      deception_evidence_score=round(score/10,3),risk_band="low" if score<30 else "high" if score>70 else "medium",
                      label="truth" if score<50 else "deception" if score>50 else "unresolved",
                      executive_summary=result["executive_summary"])
    metrics = dict(api_calls=sum(c.api_calls for c in clients),usage_missing=sum(c.usage_missing for c in clients),
                   tool_calls=sum(e["event_type"]=="tool_call" for e in bus.events),docs_read=list(read),
                   tokens={k:sum(c.tokens[k] for c in clients) for k in client.tokens},
                   latency_ms=round((time.monotonic()-start)*1000,2),tool_modes=sorted(set.union(*(c.modes for c in clients))),
                   case_scope_enforced=True,gated=gated,offline_demo=bool(tutorial),report_language=bus.language)
    return AnalysisReport(bus.run_id,case.case_id,mode_used,client.model,assessment,result["timeline_claims"],
                          audit,result["cross_exam_questions"],result["missing_evidence_requests"],metrics)
