"""Tools have no authority outside their injected case and optional local media."""
import ast
import math
import re
from datetime import date, datetime
from collections import Counter
from .ingest import normalized, tokenize
from .schemas import TEXT, ARRAY, object_schema, validate

TRANSCRIPT = ("search_transcript", "get_segment_window", "verify_evidence_claim")
ARCHIVE = ("search_archive", "read_document", "compute_math", "verify_quote")
MEDIA = ("inspect_video_frames", "analyze_audio_prosody")
NUM = {"type": "number", "minimum": 0, "maximum": 86400}
INTEGER = {"type": "integer", "minimum": 0, "maximum": 8}


def spec(name, description, args, required=None):
    return dict(type="function", name=name, description=description,
                parameters=object_schema(args, required))


TOOLS = {s["name"]: s for s in [
    spec(TRANSCRIPT[0], "Find transcript passages; scope all/context/target", dict(query=TEXT, scope=TEXT), ["query"]),
    spec(TRANSCRIPT[1], "Read nearby turns", dict(ref_id=TEXT, radius=INTEGER), ["ref_id"]),
    spec(TRANSCRIPT[2], "Check exact quote, speaker and numbered references, not truth",
         dict(claim=TEXT, cited_refs=ARRAY(TEXT), claim_type=TEXT, speaker=TEXT), ["claim", "cited_refs"]),
    spec(ARCHIVE[0], "Find up to six records from this case", dict(query=TEXT, doc_type=TEXT), ["query"]),
    spec(ARCHIVE[1], "Read one scoped record", dict(doc_id=TEXT)),
    spec(ARCHIVE[2], "Arithmetic, abs, round, time_diff_min(start,end), date_diff_days(start,end)", dict(expression=TEXT)),
    spec(ARCHIVE[3], "Verify a verbatim document quote", dict(doc_id=TEXT, quote=TEXT)),
    spec(MEDIA[0], "Extract frames within a video interval",
         dict(start_sec=NUM, end_sec=NUM, num_frames=INTEGER, crop_face={"type":"boolean"}), ["start_sec","end_sec"]),
    spec(MEDIA[1], "Estimate acoustic activity, pitch and energy", dict(start_sec=NUM, end_sec=NUM), [])
]}


def compute_math(expression):
    if len(expression) > 160:
        raise ValueError("expression length")
    tree = ast.parse(expression.strip(), mode="eval")
    if len(list(ast.walk(tree))) > 64:
        raise ValueError("too complex")

    def calc(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            result = n.value
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            result = calc(n.operand) * (-1 if isinstance(n.op, ast.USub) else 1)
        elif isinstance(n, ast.BinOp) and type(n.op) in (ast.Add, ast.Sub, ast.Mult, ast.Div):
            a, b = calc(n.left), calc(n.right)
            result = {ast.Add: lambda: a+b, ast.Sub: lambda: a-b,
                      ast.Mult: lambda: a*b, ast.Div: lambda: a/b}[type(n.op)]()
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords:
            name = n.func.id
            if name in ("time_diff_min", "date_diff_days") and len(n.args) == 2:
                a, b = [s.value for s in n.args if isinstance(s, ast.Constant) and type(s.value) is str]
                if name == "date_diff_days":
                    result = (date.fromisoformat(b)-date.fromisoformat(a)).days
                else:
                    def stamp(t):
                        return datetime.strptime(t, "%H:%M:%S" if t.count(":")==2 else "%H:%M")
                    result = (stamp(b)-stamp(a)).total_seconds()/60
            elif name == "round" and len(n.args) in (1,2):
                digits = calc(n.args[1]) if len(n.args)==2 else 0
                if type(digits) is not int or abs(digits)>10:
                    raise ValueError("precision")
                result = round(calc(n.args[0]), digits)
            elif name == "abs" and len(n.args)==1:
                result = abs(calc(n.args[0]))
            else:
                raise ValueError("unsupported function")
        else:
            raise ValueError("unsupported syntax")
        if not math.isfinite(result) or abs(result)>1e12:
            raise ValueError("out of range")
        return result
    return calc(tree.body)


def match(text, quote):
    def clean(s):
        return re.sub(r"\s+", " ", normalized(s)).strip()
    q = clean(quote)
    if not q:
        return False
    # Do not certify a number taken from the middle of a longer amount.
    return bool(re.search((r"(?<!\d)" if q[0].isdigit() else "") + re.escape(q)
                          + (r"(?!\d)" if q[-1].isdigit() else ""), clean(text)))


def ranked(query, rows):
    if "*" in normalized(query) or not tokenize(query):
        raise ValueError("invalid query")
    words = set(tokenize(query))
    stats = [(item, Counter(tokenize(text))) for item, text in rows]
    df = Counter(k for _, c in stats for k in c if k in words)
    def weight(c):
        return sum(math.log(1+(len(stats)+0.5)/(df[k]+0.5))*c[k]/(1+c[k]) for k in sorted(words & c.keys()))
    hits = [(weight(c), item) for item, c in stats]
    return [x for score,x in sorted(hits,key=lambda e:-e[0]) if score>0][:6]


class ForensicToolSandbox:
    def __init__(self, case, archive=False, media=None):
        self.rows = case.context_segments + case.target_segments
        self.refs = {r.ref:r for r in self.rows}
        self.docs = {}
        if case.scope_mode != "case_only":
            raise ValueError("SCOPE_VIOLATION")
        if archive:
            for d in case.documents:
                if d.case_id == case.case_id:
                    if d.doc_id in self.docs:
                        raise ValueError("duplicate id")
                    self.docs[d.doc_id] = d
        self.media = media
        self.allowed = TRANSCRIPT + (ARCHIVE if archive else ()) + (MEDIA if media else ())

    def execute(self, name, args):
        if name not in self.allowed:
            return {"error":"SCOPE_VIOLATION"}
        try:
            validate(args, TOOLS[name]["parameters"])
            if name in ("read_document", "verify_quote") and args["doc_id"] not in self.docs:
                return {"error":"SCOPE_VIOLATION"}
            if name in MEDIA:
                from .media import inspect
                return inspect(self.media, name, **args)
            return getattr(self, name)(**args)
        except (ValueError, SyntaxError, KeyError, TypeError, ArithmeticError, RecursionError):
            return {"error":"INVALID_ARGUMENT"}

    def search_transcript(self, query, scope="all"):
        prefix = {"all":"","context":"C","target":"T"}[scope]
        return {"hits":[s.to_dict() for s in ranked(query, [(r,r.text) for r in self.rows if r.ref.startswith(prefix)])]}

    def get_segment_window(self, ref_id, radius=1):
        i = self.rows.index(self.refs[ref_id])
        return {"segments":[s.to_dict() for s in self.rows[max(0,i-radius):i+radius+1]]}

    def verify_evidence_claim(self, claim, cited_refs, claim_type="quote", speaker=None):
        rows = [self.refs[r] for r in cited_refs if r in self.refs]
        valid = len(rows)==len(cited_refs) and len({r.speaker for r in rows})==1
        valid = valid and (not speaker or rows[0].speaker==speaker)
        return dict(verified=bool(valid and any(match(r.text, claim) for r in rows)),
                    quotes=[r.to_dict() for r in rows], invalid_refs=[r for r in cited_refs if r not in self.refs])

    def search_archive(self, query, doc_type=None):
        pairs = [(d,d.title+" "+d.content) for d in self.docs.values() if not doc_type or d.doc_type==doc_type]
        return {"hits":[dict(doc_id=d.doc_id, title=d.title, summary=d.content[:160]) for d in ranked(query, pairs)]}

    def read_document(self, doc_id):
        return self.docs[doc_id].to_dict()

    def verify_quote(self, doc_id, quote):
        return {"doc_id":doc_id,"quote":quote,"verified":match(self.docs[doc_id].content,quote)}

    def compute_math(self, expression):
        return dict(expression=expression, result=compute_math(expression))
