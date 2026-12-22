import io, zipfile
import pytest
from veritas_mas.ingest import CaseIntake, bundle, parse_file, segments
from veritas_mas.demo_cases import CASES


def test_four_original_bilingual_demos_are_numbered_and_scoped():
    assert set(CASES)=={"F02","F03","CN01","CN02"}
    for case in CASES.values():
        assert case["target_segments"][0]["ref"]=="T001"
        assert all(d["case_id"]==case["case_id"] for d in case["documents"])


def test_bilingual_sentence_and_speaker_splitting():
    rows=segments("询问人：你何时离开？ Witness: I left at noon. Then I called.", "T", "未知")
    assert [r.ref for r in rows]==["T001","T002","T003"]
    assert rows[0].speaker=="询问人"
    assert rows[1].speaker=="Witness"


def test_docx_stdlib_parser():
    xml='<w:document xmlns:w="urn:w"><w:body><w:p><w:r><w:t>第一段</w:t></w:r></w:p><w:p><w:r><w:t>Next</w:t></w:r></w:p></w:body></w:document>'.encode()
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:z.writestr("word/document.xml",xml)
    assert parse_file("sample.docx",b.getvalue())=="第一段\nNext"


def test_reject_wrong_case_scope_and_bad_references():
    case=dict(CASES["F02"])
    case["documents"]=[dict(case["documents"][0],case_id="other")]
    with pytest.raises(ValueError):bundle(case)
    assert CaseIntake().parse({"testimony":"Only one sentence."})[0]["target_segments"][0]["ref"]=="T001"
