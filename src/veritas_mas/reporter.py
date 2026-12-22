"""One set of fields for printable and machine-readable exports."""
from html import escape
import json
import re
from .schemas import DISCLAIMER
from .i18n import DISCLAIMER_EN

FORMATS = {"md":"text/markdown", "html":"text/html", "json":"application/json"}


def sections(r):
    a = r["overall_assessment"]
    en = r["audit_metrics"].get("report_language")=="en"
    def label(zh, english):
        return english if en else zh
    yield 1, label("质证准备报告 · Evidence review / ", "Evidence review report / ")+r["case_id"]
    yield 0, r["disclaimer"]
    yield 0, label("运行 ","Run ")+r["run_id"]+" · "+r["mode_used"]+" · "+r["model"]
    if r["audit_metrics"]["offline_demo"]:
        yield 0, label("离线演示 / Offline mock · 示例分数来自教学脚本，自备材料仅作整理。", "Offline mock: example scores come from teaching scripts; uploaded materials are only organized and searched.")
    if r["audit_metrics"]["gated"]:
        yield 0, label("已跳过详细复核，需补查。", "Detailed review was skipped. Further review is required.")
    yield 2, label("综合意见 / Assessment", "Assessment")
    yield 0, a["executive_summary"]
    yield 0, f"{label('矛盾支持分', 'Contradiction support')} {a['deception_support_score']} / 100 · {label('区间', 'Band')} {a['risk_band']}"
    yield 2, label("主张核验 / Claims", "Claim review")
    for c in r["timeline_claims"]:
        yield 3, f"{c['claim_id']} · {c['time_ref']} · {c['status']}"
        yield 0, "、".join(c["source_refs"])+" · "+c["claim_text"]
        yield 0, c["note"]
        for key,title in [("supporting_docs","支持"),("contradicting_docs","冲突"),("math_checks","计算")]:
            if c[key]:
                yield 0, label(title,{"支持":"Support", "冲突":"Conflict", "计算":"Calculation"}[title])+": "+", ".join(c[key])
        for v in c["verbatim_quotes"]:
            yield 0, v["doc_id"]+label("（原文核对通过）：“", " (source text verified): “")+v["quote"]+"”"
    yield 2, label("对称质证 / Review", "Symmetric review")
    s = r["symmetric_audit"]
    yield 0, label("支持：", "Support: ")+s["verified_truth_case"]
    yield 0, label("质疑：", "Challenge: ")+s["verified_deception_case"]
    for x in s["rejected_overclaims"]:
        yield 0, label("排除推断：", "Rejected overclaim: ")+x
    yield 2, label("质证问题 / Questions", "Questions for review")
    for q in r["cross_exam_questions"]:
        yield 0, f"{q['target_claim_id']} · {q['priority']} · {q['question']} {label('依据：', 'Rationale: ')}{q['rationale']}"
    yield 2, label("待调证据 / Requests", "Evidence requests")
    for v in r["missing_evidence_requests"]:
        yield 0, f"{v['item']}（{v['suggested_source']}） · {v['why_needed']}"
    yield 2, label("审计 / Audit", "Audit")
    for k,v in r["audit_metrics"].items():
        yield 0, f"{k}: {v}"


def export(report,fmt,events=()):
    language="en" if report["audit_metrics"].get("report_language")=="en" else "zh"
    r = dict(report,disclaimer=DISCLAIMER_EN if language=="en" else DISCLAIMER)
    if fmt=="json":
        return json.dumps(dict(r,events=list(events)),ensure_ascii=False,allow_nan=False,indent=2)
    if fmt=="md":
        def safe(s):
            return re.sub(r"([\\*\[\]()#_!|~\x60])",r"\\\1",escape(s.replace("\n"," "),quote=False))
        return "\n\n".join(("#"*n+" " if n else "")+safe(s) for n,s in sections(r))+"\n"
    if fmt!="html":
        raise ValueError("unknown format")
    html = [f'<!doctype html><html lang="{language}"><meta charset="utf-8"><title>Evidence review</title>',
            '<style>body{font:16px/1.7 system-ui;margin:5% auto;max-width:52em;padding:0 3%;color:#183047;'
            'overflow-wrap:anywhere}h2{color:#137565;border-bottom:1px solid #ccd}h2,h3{break-after:avoid}'
            'p{white-space:pre-wrap;margin:.45em 0}@media print{body{margin:0;font-size:11pt}}</style><body>']
    for n,s in sections(r):
        tag = "h"+str(n) if n else "p"
        html.append(f"<{tag}>{escape(s)}</{tag}>")
    return "".join(html)+"</body></html>"
