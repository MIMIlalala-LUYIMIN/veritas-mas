"""Guided examples only when the entire input matches a bundled fixture."""
import re
from .demo_cases import CASES
from .ingest import tokenize

# Search query, secondary key, expression, first finding, second finding,
# support score, open question, evidence request, source.
GUIDE = {
    "F02": ("LOCK", "CR-47", "time_diff_min('19:30:00','20:30:08')",
            "门禁原件显示 20:30:08，比陈述晚约一小时。请核对控制器 CR-47。",
            "维护单确认 CR-47 快了 60 分钟。校正后是 19:30:08，与陈述精度一致。",
            10, "锁门之后，谁保管了备用钥匙？", "当晚备用钥匙领用登记", "设施管理部门"),
    "F03": ("显示器", "PO-82", "3*1450*0.8+150",
            "发票有八折条款，折后含运费应为 3630 元。请查结算号 PO-82。",
            "回单显示学校账户实付 3630 元，与个人垫款 4500 元的说法不符。",
            90, "是否还有另一笔个人垫付？请指出对应流水。", "个人垫款凭据和原始账单", "采购与财务部门"),
    "CN01": ("货款", "HX-18", "10000-6000",
             "仅扣除到账款，余额为 4000 元。还需按流水 HX-18 查询其他抵扣。",
             "双方确认冲抵 1000 元，确认单所列余额为 3000 元。",
             72, "所称欠款的截止日是在退货冲抵之前还是之后？", "带截止日期的对账单", "交易双方财务部门")
}


class Walkthrough:
    def __init__(self, case, full):
        self.case = case
        self.key = case.case_id if case.to_dict()==CASES.get(case.case_id) else ""
        self.guide = GUIDE.get(self.key) if full else None
        self.found = []
        self.math = []
        self.full = full
        self.query = " ".join(dict.fromkeys(tokenize(case.target_segments[0].text)))[:100] or "记录"

    def run(self, stage, call):
        rows = self.case.target_segments
        guide = self.guide
        if stage=="triage":
            return dict(deception_support_score=50, executive_summary="离线演示从中性锚点开始，逐项核对陈述。")
        if stage=="route1_context":
            call("search_transcript", query=self.query, scope="target")
            call("get_segment_window", ref_id="T001", radius=1)
            for row in rows[:8]:
                call("verify_evidence_claim", claim=row.text, cited_refs=[row.ref], speaker=row.speaker)
            return dict(summary=f"拆出 {len(rows)} 条陈述，先核对原话和发言人。", leads=[r.text for r in rows])
        if stage=="route1_media":
            frames = call("inspect_video_frames", start_sec=0, end_sec=5)
            sound = call("analyze_audio_prosody", start_sec=0, end_sec=5)
            return dict(summary="只记录片段的画面与声学特征。", leads=[
                frames.get("error", f"抽取 {len(frames.get('frames',[]))} 帧"),
                sound.get("error", f"活动比例 {sound.get('active_ratio')}")])
        if stage.startswith("route2"):
            second = stage=="route2_cross_record"
            query = self.secondary if second else (guide[0] if guide else self.query)
            hits = call("search_archive",query=query).get("hits",[])
            unseen = [h["doc_id"] for h in hits if h["doc_id"] not in self.found]
            leads = []
            if unseen:
                doc = call("read_document",doc_id=unseen[0])
                quote = doc["content"][:240]
                if call("verify_quote",doc_id=unseen[0],quote=quote)["verified"]:
                    self.found.append(unseen[0])
                    leads = [unseen[0],quote]
                ids = re.findall(r"[A-Za-z]+-\d+",doc["content"])
            else:
                ids = []
            if not second:
                self.secondary = ids[0] if ids else " ".join(tokenize(rows[-1].text))[:100] or self.query
                leads.append(self.secondary)
                if guide:
                    value = call("compute_math",expression=guide[2])["result"]
                    self.math.append(f"{guide[2]} = {value}")
            if guide and (not unseen or (not second and self.secondary!=guide[1])):
                raise ValueError("demo evidence missing")
            return dict(summary=guide[3+int(second)] if guide else
                        ("已取回候选记录，需核对关联性。" if unseen else "未找到其他匹配记录。"),leads=leads)
        if stage=="symmetric_audit":
            call("get_segment_window",ref_id=rows[-1].ref)
            call("verify_evidence_claim",claim=rows[-1].text,cited_refs=[rows[-1].ref])
            positive, negative = {
                "F02": (guide[4], "锁门时间吻合，仍缺少后续出入记录。"),
                "F03": ("未计折扣时标价与运费合计为 4500 元。", guide[4]),
                "CN01": ("收款金额与流水一致。", guide[4])
            }[self.key] if guide else ("可定位陈述原文，尚待独立印证。","现有检索不能确定有无实质矛盾。")
            return dict(verified_truth_case=positive,verified_deception_case=negative,
                        rejected_overclaims=["不能凭记录差异推断主观意图。","缺少反证不等于已证实。"],
                        audit_balance=("leans_truth" if guide[5]<50 else "leans_conflict") if guide else "open")
        if stage=="synthesis":
            claims = []
            for i,r in enumerate(rows,1):
                support, against, checks = [], [], []
                status, note = "unresolved","待核对原始记录。"
                if guide:
                    a,b = self.found
                    if self.key=="F02" and i==1:
                        support,checks,status,note = [a,b],self.math,"reconciled_by_addendum",guide[4]
                    elif self.key=="F03":
                        against,checks,status,note = ([a,b] if i==1 else [b]),(self.math if i==1 else []),"contradicted",guide[4]
                    elif self.key=="CN01":
                        if i==1:
                            support,status,note = [a],"supported","到账金额与流水一致。"
                        else:
                            against,checks,status,note = [b],self.math,"disputed",guide[4]
                elif self.key=="CN02":
                    note = "实物交接与补签分属两天，需分别确认。"
                times = re.findall(r"\d+:\d+|\d+月\d+日|周二下午|第二天",r.text)
                claims.append(dict(claim_id=f"CLM-{i:02}",time_ref=" ".join(times),claim_text=r.text,
                    source_refs=[r.ref],status=status,supporting_docs=support,contradicting_docs=against,
                    math_checks=checks,note=note,verbatim_quotes=[
                        dict(doc_id=d.doc_id,quote=d.content,verified=True)
                        for d in self.case.documents if d.doc_id in support+against]))
            question,item,source = guide[6:] if guide else (
                ("谁在周二接收了资料？次日由谁补签？","交接登记原件及当日值班表","档案室")
                if self.key=="CN02" else ("请提供对应的时间、经办人及原始凭据。","与陈述对应的同期独立记录","相关记录保管方"))
            return dict(deception_support_score=guide[5] if guide else 50,
                        executive_summary=guide[4] if guide else (
                        "应分别核对周二的实物交接与次日补签。" if self.key=="CN02" else
                        "离线模式仅整理原话和候选记录，未作语义判断。"),
                        timeline_claims=claims,cross_exam_questions=[dict(priority="medium",
                        target_claim_id=claims[-1]["claim_id"],question=question,rationale=claims[-1]["note"])],
                        missing_evidence_requests=[dict(item=item,why_needed=question,suggested_source=source)])
        raise ValueError("unknown stage")
