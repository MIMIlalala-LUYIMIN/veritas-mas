import pytest
from veritas_mas.demo_cases import CASES
from veritas_mas.ingest import bundle
from veritas_mas.sandbox import ForensicToolSandbox, TOOLS, compute_math


def test_every_provider_tool_uses_function_schema():
    assert all(x["type"]=="function" for x in TOOLS.values())
    assert all("additionalProperties" in x["parameters"] for x in TOOLS.values())


def test_chinese_search_exact_quotes_and_arithmetic():
    s=ForensicToolSandbox(bundle(CASES["CN01"]),True)
    assert s.execute("search_transcript",{"query":"货款","scope":"target"})["hits"]
    d=CASES["CN01"]["documents"][1]
    assert s.execute("verify_quote",{"doc_id":d["doc_id"],"quote":"未付余额3000元"})["verified"]
    assert s.execute("compute_math",{"expression":"date_diff_days('2025-06-03','2025-06-04')"})["result"]==1
    assert compute_math("time_diff_min('19:30','20:30:08')")==60+8/60


def test_cross_case_document_is_denied_and_unavailable_tool_is_closed():
    s=ForensicToolSandbox(bundle(CASES["F02"]),True)
    assert s.execute("read_document",{"doc_id":"DOTHER_1"})=={"error":"SCOPE_VIOLATION"}
    assert s.execute("inspect_video_frames",{"start_sec":0,"end_sec":2})=={"error":"SCOPE_VIOLATION"}
    with pytest.raises(ValueError):bundle(dict(CASES["F02"],scope_mode="all_cases"))


@pytest.mark.parametrize("bad",["__import__('os').system('x')","2**100","1/0","open('x')"])
def test_math_is_restricted(bad):
    with pytest.raises((ValueError,ZeroDivisionError,OverflowError)):
        compute_math(bad)


def test_f11_foreign_duplicate_keyword_does_not_cross_case():
    from dataclasses import replace
    case=bundle(CASES["F02"])
    foreign=replace(case.documents[0],case_id="F11",doc_id="D11",content="LOCK overlap marker99")
    box=ForensicToolSandbox(replace(case,documents=[foreign]+case.documents),True)
    assert "marker99" not in str(box.execute("search_archive",{"query":"LOCK marker99"}))
    assert not box.execute("search_archive",{"query":"marker99"})["hits"]
    for name,args in [("read_document",{}),("verify_quote",{"quote":"LOCK"})]:
        assert box.execute(name,dict(args,doc_id="D11"))["error"]=="SCOPE_VIOLATION"
    assert box.execute("search_archive",{"query":"*"})["error"]=="INVALID_ARGUMENT"
    assert not box.execute("verify_evidence_claim",dict(claim="19:30",cited_refs=["T001"],speaker="other"))["verified"]
