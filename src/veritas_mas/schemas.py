"""Public wire types. Paths, credentials and session state are not report fields."""
from dataclasses import dataclass, asdict, field
from typing import Literal

DISCLAIMER = ("本工具仅用于辅助案件材料整理、证据交叉核对与质证准备，不构成法律意见或司法裁判依据；"
              "所给出的相对支持分不是已校准概率，所有分析结论均须由专业法律人员结合原始卷宗独立复核。")
Stage = Literal["intake", "triage", "route1_context", "route1_media", "route2_timeline_math",
                "route2_cross_record", "symmetric_audit", "synthesis", "done", "error"]
Actor = Literal["system", "triage_agent", "context_detective", "multimodal_specialist",
                "specialist_timeline_math", "specialist_cross_record", "symmetric_auditor",
                "legal_synthesizer", "sandbox_tools"]
EventType = Literal["stage_start", "thought", "tool_call", "tool_result", "handoff", "report_ready", "error"]


@dataclass(frozen=True)
class Record:
    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Segment(Record):
    ref: str
    speaker: str
    text: str


@dataclass(frozen=True)
class Document(Record):
    doc_id: str
    case_id: str
    doc_type: str
    date: str
    title: str
    content: str
    source_filename: str = ""


@dataclass(frozen=True)
class CaseBundle(Record):
    case_id: str
    title: str
    domain: str
    speaker_role: str
    language: str
    context_segments: list[Segment]
    target_segments: list[Segment]
    documents: list[Document] = field(default_factory=list)
    media_path: str | None = None
    scope_mode: str = "case_only"


@dataclass(frozen=True)
class TraceEvent(Record):
    seq: int
    ts_iso: str
    run_id: str
    stage: Stage
    actor: Actor
    target: Actor
    event_type: EventType
    title: str
    summary: str
    payload: dict


@dataclass(frozen=True)
class AnalysisReport(Record):
    run_id: str
    case_id: str
    mode_used: str
    model: str
    overall_assessment: dict
    timeline_claims: list[dict]
    symmetric_audit: dict
    cross_exam_questions: list[dict]
    missing_evidence_requests: list[dict]
    audit_metrics: dict
    disclaimer: str = DISCLAIMER


def object_schema(properties, required=None):
    return {"type": "object", "properties": properties, "additionalProperties": False,
            "required": list(properties) if required is None else required}


TEXT = {"type": "string", "minLength": 1}
SCORE = {"type": "number", "minimum": 0, "maximum": 100}
DECISION = object_schema({"deception_support_score": SCORE, "executive_summary": TEXT})
REVIEW = object_schema({"verified_truth_case": TEXT, "verified_deception_case": TEXT,
                        "rejected_overclaims": {"type": "array", "items": TEXT}, "audit_balance": TEXT})
FINDINGS = object_schema({"summary": TEXT, "leads": {"type": "array", "items": TEXT}})
QUESTION = object_schema({"target_claim_id": TEXT, "question": TEXT, "rationale": TEXT, "priority": TEXT})
REQUEST = object_schema({"item": TEXT, "why_needed": TEXT, "suggested_source": TEXT})
ARRAY = lambda schema: {"type": "array", "items": schema, "minItems": 1}
CLAIM = object_schema({"claim_id": TEXT, "time_ref": {"type": "string"}, "claim_text": TEXT,
                       "source_refs": ARRAY(TEXT), "status": TEXT, "note": TEXT,
                       "supporting_docs": {"type": "array", "items": TEXT},
                       "contradicting_docs": {"type": "array", "items": TEXT},
                       "math_checks": {"type": "array", "items": TEXT},
                       "verbatim_quotes": {"type": "array", "items": object_schema(
                           {"doc_id": TEXT, "quote": TEXT, "verified": {"type": "boolean"}})}})
SYNTHESIS = object_schema({**DECISION["properties"], "timeline_claims": ARRAY(CLAIM),
                           "cross_exam_questions": ARRAY(QUESTION), "missing_evidence_requests": ARRAY(REQUEST)})


def validate(value, schema):
    """Validate the subset used in our prompts and tool contracts. Never coerce scores."""
    kind = schema["type"]
    valid = {"object": dict, "array": list, "string": str, "integer": int,
             "number": (int, float), "boolean": bool}
    if not isinstance(value, valid[kind]) or (kind != "boolean" and type(value) is bool):
        raise ValueError("字段类型不符 / invalid type")
    if kind == "object":
        props = schema["properties"]
        if set(schema["required"]) - value.keys() or value.keys() - props.keys():
            raise ValueError("字段缺失或多余 / invalid fields")
        for k, v in value.items():
            validate(v, props[k])
    elif kind == "array":
        if len(value) < schema.get("minItems", 0):
            raise ValueError("empty list")
        for v in value:
            validate(v, schema["items"])
    elif kind == "string":
        if len(value.strip()) < schema.get("minLength", 0):
            raise ValueError("empty text")
    elif kind != "boolean" and not schema.get("minimum", -1e12) <= value <= schema.get("maximum", 1e12):
        raise ValueError("数值超限 / invalid number")
    return value
