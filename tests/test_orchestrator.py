import pytest
from veritas_mas.demo_cases import CASES
from veritas_mas.ingest import bundle
from veritas_mas.orchestrator import analyze, EventBus, route
from veritas_mas.llm_client import OfflineMockClient, ProviderClient, decode_stream


@pytest.mark.parametrize("key,score,needle",[("F02",10,"CR-47"),("F03",90,"PO-82"),("CN01",72,"HX-18")])
def test_complementary(key,score,needle):
    bus = EventBus()
    r = analyze(bundle(CASES[key]),bus=bus)
    assert r.mode_used=="complementary_route1_route2"
    assert r.overall_assessment["deception_support_score"]==score
    assert len(r.audit_metrics["docs_read"])==2
    assert r.audit_metrics["api_calls"]==0
    calls = [e for e in bus.events if e["event_type"]=="tool_call"]
    assert len(calls)==r.audit_metrics["tool_calls"]
    assert any(e["actor"]=="specialist_cross_record" and e["payload"]["args"].get("query")==needle for e in calls)
    assert any(q["verified"] for c in r.timeline_claims for q in c["verbatim_quotes"])


def test_limited_info_never_exposes_dossier_tools():
    bus = EventBus()
    r = analyze(bundle(CASES["F02"]),"limited_info",bus=bus)
    assert r.mode_used=="limited_info" and not r.audit_metrics["docs_read"]
    assert {e["payload"]["tool"] for e in bus.events if e["event_type"]=="tool_call"} == {
        "search_transcript","get_segment_window","verify_evidence_claim"}
    assert "CR-47" not in str(bus.events)
    assert not route(bundle(CASES["CN02"]),"auto")
    with pytest.raises(ValueError):
        route(bundle(CASES["CN02"]),"full_dossier")


def test_edited_materials_are_not_scored_like_fixtures():
    r = analyze(bundle(dict(CASES["F03"],title="Edited")))
    assert r.audit_metrics["offline_demo"]
    assert r.overall_assessment["label"]=="unresolved"
    assert all(not c["supporting_docs"] for c in r.timeline_claims)


class Alter(OfflineMockClient):
    def __init__(self,field,value):
        super().__init__()
        self.field,self.value=field,value

    def ask(self,prompt,schema,tools,execute,plan):
        result = super().ask(prompt,schema,tools,execute,plan)
        if "timeline_claims" in result:
            if self.field=="score":
                result["deception_support_score"]=self.value
            else:
                result["timeline_claims"][0][self.field]=self.value
        elif "deception_support_score" in result:
            result["deception_support_score"]=5
        return result


@pytest.mark.parametrize("field,value",[("score",True),("score",float("nan")),("score",101),("score","10"),
    ("source_refs",["T999"]),("supporting_docs",["D404"]),("math_checks",["2+2 = 8"]),
    ("verbatim_quotes",[dict(doc_id="DF02_1",quote="missing quotation",verified=True)])])
def test_invalid_final_is_not_published(field,value):
    bus=EventBus()
    with pytest.raises(ValueError):
        analyze(bundle(CASES["F02"]),client=Alter(field,value),bus=bus)
    assert bus.status=="failed" and not bus.report
    assert not any(e["stage"]=="synthesis" and e["event_type"]=="handoff" for e in bus.events)


def test_gate_and_optional_media():
    r=analyze(bundle(CASES["CN02"]),client=Alter("score",50),enable_gating=True)
    assert r.audit_metrics["gated"] and not r.audit_metrics["tool_calls"]
    bus=EventBus()
    analyze(bundle(CASES["CN02"]),media=b"invalid",bus=bus)
    assert any(e["stage"]=="route1_media" and e["payload"].get("result",{}).get("error") for e in bus.events)


def test_stream_decoders():
    import json
    def packet(delta,reason=None):
        return b"data: "+json.dumps({"choices":[dict(delta=delta,finish_reason=reason)]}).encode()
    raw=decode_stream([packet({"content":"abc"}),packet({"content":"def"},"stop")],"chat")
    assert raw["choices"][0]["message"]["content"]=="abcdef"
    with pytest.raises(ValueError):
        decode_stream([packet({"content":"abc"})],"chat")
    assert decode_stream([b'data: {"type":"response.completed","response":{"output":[]}}'],"responses")=={"output":[]}


@pytest.mark.parametrize("style",["chat","responses"])
@pytest.mark.parametrize("tool_mode",["native","json_react"])
def test_provider_wire_fixtures_only(style,tool_mode):
    import json
    from veritas_mas.schemas import FINDINGS
    seen=[]
    client=ProviderClient("http://localhost:1234/v1","fixture",api_style=style,tool_mode=tool_mode)
    def post(body):
        seen.append(body)
        fn=dict(name="search_transcript",arguments='{"query":"lock"}')
        call=len(seen)==1
        native=call and tool_mode=="native"
        content=json.dumps(dict(action=dict(tool=fn["name"],args={"query":"lock"})) if call else dict(summary="ok",leads=[]))
        if style=="responses":
            return {"output":[dict(type="function_call",**fn) if native else
                              dict(type="message",content=[dict(type="output_text",text=content)])]}
        return {"choices":[dict(message=dict(content=content,tool_calls=[dict(function=fn)] if native else []))]}
    client.post=post
    assert client.ask({},FINDINGS,["search_transcript"],lambda n,a:{"hits":["marker"]},None)["summary"]=="ok"
    assert len(seen)==2 and "marker" in str(seen[1])
    assert bool(seen[0].get("tools"))==(tool_mode=="native")
