"""Strict intake; uploaded filenames are labels, never filesystem paths."""
import base64
import csv
import io
import json
import re
import secrets
import unicodedata
import zipfile
from importlib.util import find_spec
from pathlib import Path
from xml.etree import ElementTree as ET

from .schemas import CaseBundle, Document, Segment

MEDIA = {".mp4", ".mov", ".webm", ".wav", ".mp3", ".m4a"}
MAX_BYTES = 24 * 1024 * 1024


def capabilities():
    def has(module):
        return find_spec(module) is not None
    return dict(txt_md_csv_json=True, docx=True, pdf=has("pypdf"),
                media_video=has("av") and has("cv2") and has("numpy"), media_audio=has("av") and has("numpy"))


def normalized(text):
    return unicodedata.normalize("NFKC", text).casefold()


def tokenize(text):
    out = []
    for word in re.findall(r"[a-z0-9]+(?:[._/-][a-z0-9]+)*|[\u3400-\u9fff]+", normalized(text)):
        if word[0].isascii():
            out.append(word)
        else:
            out.extend(word)
            out.extend(word[i:i+2] for i in range(len(word)-1))
    return out


def segments(text, prefix, speaker):
    result = []
    for line in text.splitlines():
        who, body = speaker, line.strip()
        match = re.match(r"^([^\d:：。！？.!?]{1,22})[:：]\s*(.+)", body)
        if match:
            who, body = match.groups()
        for part in re.split(r"(?<=[。！？!?])\s*|(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bMrs)(?<=\.)\s+", body):
            turn = re.match(r"^([^\d:：。！？.!?]{1,22})[:：]\s*(.+)", part)
            if turn:
                who,part = turn.groups()
            if part.strip():
                result.append(Segment(f"{prefix}{len(result)+1:03}", who.strip(), part.strip()))
    return result


def parse_file(name, raw):
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("文件为空或过大")
    ext = Path(name).suffix.lower()
    if ext == ".docx":
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > 8_000_000:
                raise ValueError("DOCX 正文过大")
            xml = archive.read(info)
        if b"<!" in xml.replace(b"\0", b""):
            raise ValueError("不支持 XML 声明实体")
        root = ET.fromstring(xml)
        return "\n".join("".join(x.text or "" for x in p.findall(".//{*}t"))
                         for p in root.findall(".//{*}p"))
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ValueError("PDF 扩展不可用，请转为文本或安装 pdf 扩展") from None
        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages)
    if ext not in (".txt", ".md", ".csv", ".json"):
        raise ValueError("不支持的文件格式")
    text = raw.decode("utf-8-sig")
    if ext == ".csv":
        return "\n".join(" | ".join(row) for row in csv.reader(io.StringIO(text)))
    if ext == ".json":
        return json.dumps(json.loads(text), ensure_ascii=False, indent=2)
    return text


def _id(s):
    if not isinstance(s, str) or not re.fullmatch(r"[\w.-]{1,80}", s):
        raise ValueError("编号格式无效")
    return s


def _text(s, limit=200000, optional=False):
    if not isinstance(s, str) or (not optional and not s.strip()) or len(s) > limit or "\0" in s:
        raise ValueError("材料为空或超出长度限制")
    return s.strip()


def bundle(data):
    if data.get("scope_mode", "case_only") != "case_only":
        raise ValueError("SCOPE_VIOLATION")
    cid = _id(data["case_id"])
    def rows(prefix, group):
        if len(group) > 999:
            raise ValueError("片段超过 999 条，请拆分")
        result = []
        for i, x in enumerate(group, 1):
            if x["ref"] != f"{prefix}{i:03}":
                raise ValueError("笔录编号不连续")
            result.append(Segment(x["ref"], _text(x["speaker"], 90), _text(x["text"])))
        return result
    targets = rows("T", data["target_segments"])
    contexts = rows("C", data.get("context_segments", []))
    if not targets or sum(len(s.text) for s in targets + contexts) > 100000:
        raise ValueError("请提供有效陈述（最多十万字符）")
    docs = []
    for x in data.get("documents", []):
        if x.get("case_id") != cid:
            raise ValueError("SCOPE_VIOLATION")
        docs.append(Document(_id(x["doc_id"]), cid, _text(x.get("doc_type", "record"), 80),
                             _text(x.get("date", ""), 60, True), _text(x["title"], 256),
                             _text(x["content"]), _text(x.get("source_filename", ""), 256, True)))
    if len({d.doc_id for d in docs}) != len(docs) or len(docs) > 128:
        raise ValueError("卷宗编号重复或超过 128 份")
    return CaseBundle(cid, _text(data.get("title") or cid, 256), _text(data.get("domain") or "general", 100),
                      _text(data.get("speaker_role") or "当事人", 90), _text(data.get("language") or "auto", 20),
                      contexts, targets, docs, data.get("media_path") or None)


class CaseIntake:
    def parse(self, data, save_media=None):
        cid = data.get("case_id") or "CASE_" + secrets.token_hex(4)
        docs = list(data.get("documents", []))
        parts = {"context": [data.get("context", "")],
                 "target": [data.get("testimony") or data.get("target", "")]}
        warnings = []
        media = None
        for f in data.get("files", []):
            name = re.split(r"[/\\]", f["name"])[-1]
            raw = base64.b64decode(f.get("base64") or f.get("data", ""), validate=True)
            if Path(name).suffix.lower() in MEDIA:
                if media or not raw or not save_media:
                    raise ValueError("只允许一份非空音视频")
                media = (name, raw)
                continue
            if name.lower().endswith(".pdf") and not capabilities()["pdf"]:
                warnings.append("未加载 PDF，请安装 pdf 扩展或粘贴文本：" + name)
                continue
            try:
                text = parse_file(name, raw)
            except Exception:
                raise ValueError("文件无法解析，请检查格式及 UTF-8 编码") from None
            if not text.strip():
                raise ValueError("无可读取文字，扫描件请先转写")
            key = f.get("role", "document")
            if key in parts:
                parts[key].append(text)
            else:
                docs.append(dict(doc_id=f"D{len(docs)+1:03}", case_id=cid, title=name, content=text,
                                 source_filename=name, doc_type=f.get("doc_type", "record")))
        who = data.get("speaker_role") or "当事人"
        case = bundle(dict(data, case_id=cid, documents=docs, media_path=None,
                           context_segments=[s.to_dict() for s in segments("\n".join(parts["context"]), "C", "背景")],
                           target_segments=[s.to_dict() for s in segments("\n".join(parts["target"]), "T", who)]))
        result = case.to_dict()
        if media:
            result["media_path"] = save_media(cid, *media)
            caps = capabilities()
            for key, label in [("media_video", "视频抽帧"), ("media_audio", "声学分析")]:
                if not caps[key]:
                    warnings.append(label + "扩展未安装，将跳过该项")
        return result, warnings
