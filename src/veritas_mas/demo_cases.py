"""Entirely fictional teaching materials. No labels are sent to a provider."""
from .ingest import CaseIntake


def make(cid, title, domain, role, context, testimony, records):
    docs = [dict(case_id=cid, doc_id=f"D{cid}_{i}", doc_type=kind, title=name,
                 date=date, content=text) for i, (kind, date, name, text) in enumerate(records, 1)]
    data, _ = CaseIntake().parse(dict(case_id=cid, title=title, domain=domain, speaker_role=role,
                                    context=context, testimony=testimony, documents=docs))
    return data


CASES = {
    "F02": make("F02", "冷藏室门禁校时", "access", "实验员 / Technician",
                "冷藏室 B 门禁复核。Review the lock time for cold room B.",
                "10月12日我在19:30锁上B室。I did not return that night.",
                [("log", "2025-10-12", "B室门禁日志 / Lock log", "B室锁门 LOCK 20:30:08 · controller CR-47"),
                 ("service", "2025-10-13", "校时维护单 / Service ticket", "CR-47 时钟快60分钟。Clock ahead by 60 minutes on Oct 12."),
                 ("log", "2025-10-12", "巡检交接簿 / Shift log", "21:10 备用钥匙交接，未记录领用人。Spare key holder not recorded.")]),
    "F03": make("F03", "显示器采购款", "purchase", "采购员 / Buyer",
                "核对发票金额和付款人。Check the invoice and payer.",
                "三台显示器每台1450元，加运费150元，共4500元。I paid all 4500 from my personal card.",
                [("invoice", "2025-03-18", "显示器发票 / Monitor invoice", "显示器 3 × 1450，八折，运费150，结算号 PO-82。"),
                 ("ledger", "2025-03-19", "付款回单 / Receipt", "PO-82 学校账户实付3630元。Institutional transfer: 3630.")]),
    "CN01": make("CN01", "仓储货款对账", "settlement", "供货方",
                 "双方对剩余货款有争议。核对到账和冲抵明细。",
                 "6月3日我们收到货款6000元。合同总价10000元，对方还欠4000元。",
                 [("bank", "2025-06-03", "货款到账明细", "货款到账6000元，结算流水 HX-18。"),
                  ("memo", "2025-06-04", "退货冲抵确认单", "HX-18 双方确认退货冲抵1000元，未付余额3000元。")]),
    "CN02": make("CN02", "档案交接笔录", "handover", "保管员",
                 "询问人：请说明交接日期和登记过程。",
                 "周二下午我把资料交给了值班员。交接登记是第二天补签的。", [])
}
LABELS = {"F02": "truth", "F03": "deception"}
