"""Reject unreviewed files and changes to the approved fictional corpus."""
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from xml.etree import ElementTree as ET
import pytest

ROOT=Path(__file__).resolve().parents[1]
APPROVED_DEMOS="e6a61a8b08a80fa3f31e9418a29db8cfa4aac780eb8e5bc3f7961b34d5263be5"
# No third-party URLs, binary assets, local configuration or data files ship here.
PATTERNS={
    "dataset": r"trial[_-](?:lie|truth)[_-]|real[\W_]*life[\W_]*(?:trial[\W_]*)?deception|s0"+"69"+r"\b|s0"+"69"+r"[_-]|rl"+"td",
    "private provider":r"0l{3}0[.]cn|gpt[-_ ]?6[.]3[-_ ]?as"+"tra",
    "credential":r"\bs[k]-[\w-]{5,}|-----BEGIN [\w ]*PRIVATE KEY|(?:api[_-]?key|token|password|secret)\s*[:=]\s*[\x22']?[\w-]{12,}",
    "absolute path":r"(?<!\w)[a-z]:[\\/](?!/)|(?:/home/|/users/|/root/|/mnt/|/nas/|/var/tmp/|/opt/|/tmp/)[\w.-]+|file[:][/]{2}|\\\\[\w.-]+\\[\w.-]+",
    "remote url":r"(?:https?|ftp)://(?!localhost[:/]|127[.]0[.]0[.]1[:/])|youtu[.]?be(?:[.]com)?/|vimeo[.]com/",
    "embedded material":r"data:(?:image|audio|video)/[^;]+;base64,[a-z0-9+/]{20}|[a-z0-9+/]{280,}={0,2}",
    "trial reference":r"\b(?:state|people|united states)\s+v[s]?[.]\s+\w+|\b(?:defendant|plaintiff|witness)\s+[A-Z][a-z]+\s+[A-Z][a-z]+",
}
TOP={".env.example",".gitignore","README.md","README_ZH.md","LICENSE","pyproject.toml","MANIFEST.in"}
ALLOWED=r"(?:src/veritas_mas/\w+[.]py|tests/(?:test_\w+[.]py|chrome_offline[.]cjs)|web/(?:app[.]js|i18n[.]js|styles[.]css|index[.]html))"
DIAGRAMS={f"docs/assets/{name}-{language}.svg" for name in ("workflow","debate") for language in ("en","zh")}
SVG_NAMESPACE="http"+"://www.w3.org/2000/svg"


def safe_diagram(content):
    if "<!" in content:
        return False
    try:
        root=ET.fromstring(content)
    except ET.ParseError:
        return False
    allowed={"svg","title","desc","rect","text","tspan","path"}
    attributes={"xmlns","width","height","viewBox","role","aria-labelledby","id","x","y","rx",
                "fill","stroke","font-family","font-size","font-weight","text-anchor","dy","d","stroke-width"}
    return root.tag=="{"+SVG_NAMESPACE+"}svg" and all(
        node.tag in {"{"+SVG_NAMESPACE+"}"+tag for tag in allowed}
        and set(node.attrib)<=attributes
        and all(not re.search(r"url\s*\(|(?:https?|data|file):",value,re.I) for value in node.attrib.values())
        for node in root.iter())


def flags(name,content):
    bad=[]
    if name not in TOP and name!="docs/generate_visuals.py" and name not in DIAGRAMS and not re.fullmatch(ALLOWED,name):
        bad.append("unexpected file")
    if name in DIAGRAMS:
        if not safe_diagram(content):
            bad.append("unsafe diagram")
        # The fixed XML namespace identifies SVG syntax; it never loads a URL.
        content=content.replace('xmlns="'+SVG_NAMESPACE+'"',"")
    if name in {"README.md","README_ZH.md"}:
        content=content.replace("RL"+"TD (Pérez-Rosas et al., ACM ICMI 2015, DOI 10.1145/2818346.2820758)","")
        content=content.replace("RL"+"TD（Pérez-Rosas 等，ACM ICMI 2015，DOI：10.1145/2818346.2820758）","")
    text=unicodedata.normalize("NFKC",name+"\n"+content)
    if "\x00" in text:
        bad.append("binary")
    for label,pattern in PATTERNS.items():
        if re.search(pattern,text,re.I):
            bad.append(label)
    return bad


def test_release_tree():
    hits=[]
    count=0
    for path in ROOT.rglob("*"):
        relative=path.relative_to(ROOT)
        if relative.parts[0]==".git":
            continue
        if path.is_symlink():
            hits.append((str(relative),"link"))
            continue
        if path.is_dir():
            continue
        count+=1
        try:
            issues=flags(relative.as_posix(),path.read_text(encoding="utf-8"))
        except (UnicodeError,OSError):
            issues=["unreadable"]
        if issues:
            hits.append((str(relative),issues))
    print(f"Release files: {count}; flagged files: {len(hits)}")
    assert not hits,hits


def test_fictional_corpus_matches_reviewed_text():
    from veritas_mas.demo_cases import CASES
    assert hashlib.sha256(json.dumps(CASES,sort_keys=True).encode()).hexdigest()==APPROVED_DEMOS


@pytest.mark.parametrize("name,fragment",[("data.bin",""),("a.csv",""),("photo.jpg",""),
    ("README.md","trial_"+"truth_"+"123"),("README.md","s0"+"69_f0"),
    ("README.md","s"+"k-"+"x"*16),("README.md","Z"+":/data/"),
    ("README.md","https"+"://example.invalid"),("README.md","State "+"v. Fictional"),
    ("README.md","Witness "+"Example Example"),("README.md","gpt-"+"6.3-"+"astra")])
def test_gate_rejects_synthetic_markers(name,fragment):
    assert flags(name,fragment)


def test_scanner_accepts_only_the_documented_academic_citation():
    cite = "RL"+"TD (Pérez-Rosas et al., ACM ICMI 2015, DOI 10.1145/2818346.2820758)"
    assert not flags("README.md", cite)
    assert "dataset" in flags("web/app.js", cite)


def test_scanner_rejects_cache_and_private_content_in_allowed_source():
    assert flags("tests/__pycache__/unexpected.pyc", "")
    for marker,label in [("".join(("Rea", "lLifeDec", "eptionDetection")), "dataset"),
                         ("https"+"://api."+"0l"+"ll0.cn/v1", "private provider"),
                         ("api_"+"key='"+"x"*24+"'", "credential"),
                         ("/"+"nas/secret", "absolute path")]:
        assert label in flags("src/veritas_mas/ingest.py", marker)

@pytest.mark.parametrize('payload',[
    '<script>alert(1)</script>',
    '<image href="asset.png"/>',
    '<foreignObject><p>hidden</p></foreignObject>',
    '<path d="M0 0" onclick="alert(1)"/>',
    '<rect fill="url(#hidden)"/>',
])
def test_documentation_svg_rejects_active_or_embedded_content(payload):
    svg='<svg xmlns="'+SVG_NAMESPACE+'">'+payload+'</svg>'
    assert 'unsafe diagram' in flags('docs/assets/debate-en.svg',svg)


def test_documentation_svg_still_scans_sensitive_text():
    svg='<svg xmlns="'+SVG_NAMESPACE+'"><text>trial_'+'lie_123</text></svg>'
    assert 'dataset' in flags('docs/assets/debate-en.svg',svg)
    for name in DIAGRAMS:
        assert not flags(name,(ROOT/name).read_text(encoding='utf-8'))
    assert flags('docs/assets/unreviewed.svg','<svg/>')
