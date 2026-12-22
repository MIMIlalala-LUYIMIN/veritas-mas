"""Translate generated commentary only; source evidence is never translated."""
import re

EN = {'本工具仅用于辅助案件材料整理、证据交叉核对与质证准备，不构成法律意见或司法裁判依据；所给出的相对支持分不是已校准概率，所有分析结论均须由专业法律人员结合原始卷宗独立复核。': 'This tool '
                                                                                          'only helps '
                                                                                          'organize '
                                                                                          'case '
                                                                                          'materials, '
                                                                                          'cross-check '
                                                                                          'records and '
                                                                                          'prepare '
                                                                                          'questions. '
                                                                                          'It is not '
                                                                                          'legal advice '
                                                                                          'or a basis '
                                                                                          'for a '
                                                                                          'judicial '
                                                                                          'decision. '
                                                                                          'Relative '
                                                                                          'support '
                                                                                          'scores are '
                                                                                          'not '
                                                                                          'calibrated '
                                                                                          'probabilities. '
                                                                                          'A qualified '
                                                                                          'legal '
                                                                                          'professional '
                                                                                          'must '
                                                                                          'independently '
                                                                                          'review every '
                                                                                          'conclusion '
                                                                                          'against the '
                                                                                          'original '
                                                                                          'records.',
 '离线演示从中性锚点开始，逐项核对陈述。': 'The offline walkthrough starts from a neutral anchor and checks each '
                        'statement.',
 '只记录片段的画面与声学特征。': 'Record observable visual and acoustic features only.',
 '已取回候选记录，需核对关联性。': 'Candidate records were retrieved; their relevance still needs review.',
 '未找到其他匹配记录。': 'No further matching records were found.',
 '门禁原件显示 20:30:08，比陈述晚约一小时。请核对控制器 CR-47。': 'The lock record shows 20:30:08, about one hour later than '
                                           'stated. Check controller CR-47.',
 '维护单确认 CR-47 快了 60 分钟。校正后是 19:30:08，与陈述精度一致。': 'The service ticket confirms that CR-47 was 60 minutes '
                                                'fast. Corrected time: 19:30:08, consistent with the '
                                                'stated precision.',
 '锁门之后，谁保管了备用钥匙？': 'Who held the spare key after the room was locked?',
 '当晚备用钥匙领用登记': 'Spare-key sign-out register for that evening',
 '设施管理部门': 'Facilities management',
 '发票有八折条款，折后含运费应为 3630 元。请查结算号 PO-82。': 'The invoice includes a 20% discount. The total including '
                                        'delivery should be CNY 3,630. Check settlement PO-82.',
 '回单显示学校账户实付 3630 元，与个人垫款 4500 元的说法不符。': 'The receipt records a CNY 3,630 institutional transfer, '
                                         'conflicting with the claimed CNY 4,500 personal payment.',
 '是否还有另一笔个人垫付？请指出对应流水。': 'Was there another personal payment? Identify the corresponding transaction.',
 '个人垫款凭据和原始账单': 'Personal-payment evidence and original invoices',
 '采购与财务部门': 'Procurement and finance departments',
 '仅扣除到账款，余额为 4000 元。还需按流水 HX-18 查询其他抵扣。': 'Subtracting only the received payment leaves CNY 4,000. '
                                          'Check HX-18 for other offsets.',
 '双方确认冲抵 1000 元，确认单所列余额为 3000 元。': 'Both parties confirmed a CNY 1,000 offset. The confirmation lists a '
                                   'CNY 3,000 balance.',
 '所称欠款的截止日是在退货冲抵之前还是之后？': 'Does the claimed balance refer to a date before or after the return offset?',
 '带截止日期的对账单': 'A reconciliation statement with an explicit cutoff date',
 '交易双方财务部门': "Both parties' finance departments",
 '锁门时间吻合，仍缺少后续出入记录。': 'The lock time is consistent, but later access records are still missing.',
 '未计折扣时标价与运费合计为 4500 元。': 'The listed prices and delivery total CNY 4,500 before discount.',
 '收款金额与流水一致。': 'The received amount matches the transaction record.',
 '到账金额与流水一致。': 'The received amount matches the transaction record.',
 '可定位陈述原文，尚待独立印证。': 'The statement can be located in the transcript, but independent corroboration is '
                    'still needed.',
 '现有检索不能确定有无实质矛盾。': 'The available search results cannot establish whether there is a substantive '
                    'contradiction.',
 '不能凭记录差异推断主观意图。': 'A difference between records does not establish intent.',
 '缺少反证不等于已证实。': 'Absence of contrary evidence is not confirmation.',
 '待核对原始记录。': 'Check against the original records.',
 '实物交接与补签分属两天，需分别确认。': 'The physical handover and later signature occurred on different days; verify '
                       'each separately.',
 '谁在周二接收了资料？次日由谁补签？': 'Who received the records on Tuesday, and who signed the next day?',
 '交接登记原件及当日值班表': 'Original handover register and duty roster',
 '档案室': 'Records office',
 '请提供对应的时间、经办人及原始凭据。': 'Provide the relevant times, responsible persons and original supporting '
                       'records.',
 '与陈述对应的同期独立记录': 'Independent contemporaneous records corresponding to the statement',
 '相关记录保管方': 'Relevant records custodian',
 '应分别核对周二的实物交接与次日补签。': "Verify Tuesday's physical handover separately from the signature added the next "
                       'day.',
 '离线模式仅整理原话和候选记录，未作语义判断。': 'Offline mode only organizes the original wording and candidate records; it '
                           'makes no semantic assessment.',
 '初筛锚点': 'Initial anchor',
 '仅根据笔录给出初步矛盾支持分。': 'Establish an initial contradiction-support anchor from the transcript only.',
 '语境核查': 'Context review',
 '按发言人拆分主张，核对原话和编号，列出待查实体。': 'Separate claims by speaker, verify wording and references, and identify '
                             'entities to check.',
 '视听观察': 'Media observations',
 '记录可观察的画面和声学特征，不据此推断真假。': 'Record observable visual and acoustic features without inferring '
                           'truthfulness.',
 '时间与金额': 'Timeline and arithmetic',
 '检索并调阅原件，复算时间或金额，传递二级线索。': 'Find and read source records, check times or amounts, and pass secondary '
                            'identifiers onward.',
 '跨记录核查': 'Cross-record review',
 '按上一位专家提供的线索另查补充记录，核对原文。': "Use the preceding reviewer's leads to find additional records and verify "
                            'source wording.',
 '对称质证': 'Symmetric review',
 '分别审查支持和反对证据，指出过度解读。': 'Review supporting and challenging evidence separately and identify overclaims.',
 '综合报告': 'Evidence report',
 '逐项列出主张、引文、问题和待调材料。只引用已读卷宗，原样复制计算记录。': 'List claims, quotations, questions and evidence requests. Cite '
                                        'only inspected records and copy calculations exactly.',
 '核查任务': 'Review task',
 '材料接收': 'Materials received',
 '笔录与外部卷宗联合核查': 'Combined review of statements and external records',
 '仅核查内部材料': 'Review internal materials only',
 '已返回工具观察': 'Tool observation returned',
 '整理完成': 'Review complete',
 '可查阅主张矩阵并导出报告。': 'The claim matrix and exportable report are ready.',
 '分析中止': 'Review stopped',
 '输入、模型响应或证据引用未通过检查，未生成报告。': 'Input, model output or evidence references failed validation. No report '
                             'was generated.',
 '未复核': 'Not reviewed',
 '快速门控跳过核查，请补充完整复核。': 'Gating skipped detailed review. Complete a full review before relying on the '
                      'report.'}
DISCLAIMER_EN = EN[next(k for k in EN if k.startswith("本工具"))]
GENERATED_FIELDS = {"summary", "executive_summary", "note", "question", "rationale",
                    "item", "why_needed", "suggested_source", "verified_truth_case",
                    "verified_deception_case", "rejected_overclaims"}

def text(value, language="zh"):
    if language != "en" or not isinstance(value, str):
        return value
    if value in EN:
        return EN[value]
    match = re.fullmatch(r"拆出 (\d+) 条陈述，先核对原话和发言人。", value)
    if match:
        return f"Identified {match[1]} statements; check their wording and speakers first."
    return value

def generated(value, language="zh"):
    # Protected fields include claim_text, quote, source_refs, time_ref,
    # tool arguments/results, filenames and the evidence carried in leads.
    if isinstance(value, list):
        return [generated(item, language) for item in value]
    if isinstance(value, dict):
        return {key: ([text(item, language) for item in val] if isinstance(val, list)
                      else text(val, language)) if key in GENERATED_FIELDS
                else generated(val, language) if isinstance(val, (dict, list)) else val
                for key, val in value.items()}
    return value

def localize_report(report, language):
    from dataclasses import replace
    if language != "en":
        return report
    return replace(report,
                   overall_assessment=generated(report.overall_assessment, language),
                   timeline_claims=generated(report.timeline_claims, language),
                   symmetric_audit=generated(report.symmetric_audit, language),
                   cross_exam_questions=generated(report.cross_exam_questions, language),
                   missing_evidence_requests=generated(report.missing_evidence_requests, language),
                   disclaimer=DISCLAIMER_EN)
