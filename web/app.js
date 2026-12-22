"use strict";
const $ = selector => document.querySelector(selector);
const all = selector => Array.from(document.querySelectorAll(selector));
function node(tag, content = "", css = "") {
  const e = document.createElement(tag);
  e.className = css;
  e.textContent = content;
  return e;
}
function button(title, action) {
  const e = node("button", title);
  e.onclick = action;
  return e;
}
async function api(path, body) {
  const response = await fetch("/api/" + path, body ? {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)
  } : {});
  const data = await response.json();
  if (!response.ok) throw Error(tr(data.error));
  return data;
}
function drawer(title, text) {
  $("#drawerTitle").textContent = title;
  $("#detail").replaceChildren(typeof text === "string" ? document.createTextNode(text)
    : node("pre", JSON.stringify(text,null,2)));
  $("#drawer").showModal();
}
$("#close").onclick = () => $("#drawer").close();
$("#theme").onclick = () => document.body.classList.toggle("dark");
$("#guide").onclick = () => drawer(tr("使用说明"), [
  tr("1　选择虚构案例，或新建案件、粘贴陈述并上传材料。文件可指定为陈述、背景或卷宗。"),
  tr("2　点击“预览分段与卷宗”检查发言人、编号与原文。无卷宗时自动使用路线一。"),
  tr("3　开始核查。圆桌按事件顺序回放，点击原始记录查看参数和返回。报告可单独导出。"),
  tr("离线模式不调用模型。内置案例使用教学脚本；自备材料只做检索和整理，50 为中性占位。"),
  tr("支持 UTF-8 文本、MD、CSV、JSON、DOCX；PDF 与音视频需相应扩展。材料总计不超过 24 MiB。"),
  $("#disclaimer").textContent
].join("\n\n"));

const actors = {
  triage_agent:[tr("初筛员"),tr("初步锚点"),"M5 3h14v18H5z M8 8h8M8 12h5M8 16h3"],
  context_detective:[tr("语境核查"),tr("笔录与引文"),"M4 4h15v11H9l-5 5z M8 8h7M8 11h4"],
  multimodal_specialist:[tr("视听观察"),tr("画面与声学"),"M3 10v4M7 6v12M12 3v18M17 8v8M21 10v4"],
  specialist_timeline_math:[tr("时间与金额"),tr("原件与计算"),"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 6v6l4 2"],
  specialist_cross_record:[tr("跨记录核查"),tr("二跳检索"),"M4 4h12v4M4 4v15h6M18 14a4 4 0 1 1-8 0 4 4 0 1 1 8 0M17 17l4 4M7 8h4"],
  symmetric_auditor:[tr("对称质证"),tr("支持与质疑"),"M12 3v17M7 20h10M3 6h18M6 6l-4 9q4 4 8 0zM18 6l-4 9q4 4 8 0z"],
  legal_synthesizer:[tr("综合整理"),tr("问题与待查项"),"M6 3h12v18H6zM9 8h6M9 12h6M9 16l2 2 4-4"],
  sandbox_tools:[tr("工具箱"),tr("按需调用"),"M3 7h18v13H3zM8 7V4h8v3M3 12h18M10 12v3h4v-3"],
  system:[tr("系统")]
};
const toolNames = {
  search_transcript:tr("检索笔录"), get_segment_window:tr("展开问答"), verify_evidence_claim:tr("核对原话"),
  search_archive:tr("检索卷宗"), read_document:tr("调阅原件"), compute_math:tr("复算差额"),
  verify_quote:tr("逐字核引"), inspect_video_frames:tr("抽取画面"), analyze_audio_prosody:tr("声学统计")
};
const statusNames = {
  reconciled_by_addendum:tr("补充记录已解释"), supported:tr("记录吻合"), unresolved:tr("待核查"),
  disputed:tr("存在争议"), contradicted:tr("记录冲突")
};
function icon(container, role) {
  // Only static vector paths are inserted as markup.
  container.innerHTML = '<svg viewBox="0 0 24 24"><path d="' + actors[role][2] + '"/></svg>';
}
icon($("#hubIcon"),"sandbox_tools");
const caseTitles={F02:"Cold-room clock check",F03:"Monitor purchase payment",CN01:"Warehouse payment reconciliation",CN02:"Archive handover statement"};
let points = {}, demos, uploads = [], records = [], trace = [], queue = [], activeId, report, ready;
let paused = false, fast = false, timer, cursor = 0, pending = false;
function layout(full, media) {
  const roles = Object.keys(actors).filter(role => {
    if (role === "system" || role === "sandbox_tools") return false;
    if (role === "triage_agent") return !full;
    if (role === "multimodal_specialist") return media;
    return full || !role.startsWith("specialist");
  });
  points = {sandbox_tools:[250,200], system:[250,200]};
  all(".agent").forEach(e => e.remove());
  roles.forEach((role,i) => {
    const angle = 2*Math.PI*i/roles.length - Math.PI/2;
    const x = 250+179*Math.cos(angle), y = 200+141*Math.sin(angle);
    points[role] = [x,y];
    const agent = node("div","","agent");
    agent.dataset.role = role;
    agent.style.left = x/5 + "%";
    agent.style.top = y/4 + "%";
    const glyph = node("i");
    icon(glyph,role);
    agent.append(glyph,node("b",actors[role][0]),node("small",actors[role][1]));
    $("#roundtable").append(agent);
  });
  $("#route").textContent = (full ? tr("路线一 + 二　联合核查") : tr("路线一　有限信息")) + "　/　" + roles.length + tr(" 位核查角色");
}
function focusRole(e) {
  if (!actors[e.actor]) return;
  const a = points[e.actor], b = points[e.target];
  const line = a && b && e.actor!==e.target && e.target!=="system" && e.actor!=="system"
    ? "M"+a.join(" ")+" L"+b.join(" ") : "";
  for (const key of ["#wire","#beam"]) $(key).setAttribute("d",line);
  all(".agent").forEach(agent => {
    const current = agent.dataset.role===e.actor;
    const next = agent.dataset.role===e.target;
    agent.classList.toggle("active",current);
    agent.classList.toggle("receiving",next && !current);
    agent.classList.toggle("muted",!current && !next && e.stage!=="done");
  });
  const tool = e.payload.tool;
  $("#hub").classList.toggle("active",!!tool);
  $("#hubName").textContent = toolNames[tool] || (e.stage==="done" ? tr("完成核查") : tr("案件材料"));
  $("#hubInfo").textContent = tool ? (e.event_type==="tool_call" ? tr("调用中") : tr("已返回")) : tr("本案范围");
}
function say(e) {
  const {tool,args,result} = e.payload;
  if (e.event_type==="tool_call") return tr("调用")+toolNames[tool]+" · "+Object.values(args).join(" / ");
  if (e.event_type!=="tool_result") return e.summary;
  if (result.error) return tr("本次未取得观察：")+result.error;
  if (result.hits) return tr("匹配 ")+result.hits.length+tr(" 条：")+result.hits.map(v=>v.title||v.ref).join("、");
  if (result.segments) return result.segments.map(s=>s.ref+" "+s.text).join(" ");
  if (result.content) return result.title+"："+result.content;
  if (result.expression) return result.expression+" = "+result.result;
  if ("verified" in result) return (result.verified?tr("原文匹配"):tr("未通过核对"))+" · "+(result.quote||args.claim);
  if (result.frames) return tr("提取 ")+result.frames.length+tr(" 帧");
  return tr("声学活动比例 ")+result.active_ratio+tr("，停顿 ")+result.pause_count+tr(" 次。");
}
function playStep(e) {
  focusRole(e);
  const speaker = actors[e.actor][0];
  const relay = e.target!==e.actor && e.target!=="system" && actors[e.target] ? " → "+actors[e.target][0] : "";
  const msg = node("article","","message");
  const line = say(e);
  msg.append(node("b",speaker+relay),node("p",line.length>200 ? line.slice(0,200)+"…" : line),
    button(tr("原始记录  ↗"),()=>drawer(e.title,e)));
  $("#conversation").append(msg);
  $("#conversation").scrollTop = $("#conversation").scrollHeight;
}
function play() {
  clearTimeout(timer);
  while (cursor<queue.length && (!paused || fast)) {
    playStep(queue[cursor++]);
    if (!fast) break;
  }
  $("progress").max = Math.max(1,queue.length);
  $("progress").value = cursor;
  $("#counter").textContent = cursor+" / "+queue.length;
  if (ready && cursor===queue.length && pending) {
    controls(false);
    $("#connection").textContent = report ? tr("核查完成") : tr("核查未完成");
    if (report) render(report);
    if (fast && report) $("#results").scrollIntoView({block:"start"});
    return;
  }
  if (!paused && cursor<queue.length) {
    timer=setTimeout(play,queue[cursor-1].event_type==="handoff" ? 1500 : 630);
  } else if (!paused && pending && !ready) {
    timer=setTimeout(play,630);
  } else timer=null;
}
function controls(enabled) {
  pending = enabled;
  for (const key of ["#pause","#next","#skip"]) $(key).disabled = !enabled;
  for (const key of ["#fields","#fresh","#start","#preview","#language"]) $(key).disabled = enabled;
}
$("#pause").onclick=()=>{
  paused=!paused;
  $("#pause").textContent=paused?tr("继续"):tr("暂停");
  if (paused) clearTimeout(timer); else play();
};
$("#next").onclick=()=>{
  paused=true;
  clearTimeout(timer);
  $("#pause").textContent=tr("继续");
  if (cursor<queue.length) playStep(queue[cursor++]);
  play();
};
$("#skip").onclick=()=>{fast=true;play()};
$("#auditToggle").onclick=()=>drawer(tr("审计详情"),{events:trace,report});
function connect(id) {
  const path="runs/"+id;
  const source=new EventSource("/api/"+path+"/events?after_seq=0");
  function accept(e) {
    if (e.seq<=trace.length) return;
    trace.push(e);
    $("#count").textContent = trace.length+tr(" 条事件");
    if (e.event_type!=="stage_start") queue.push(e);
    if (!timer && !paused && cursor<queue.length) play();
  }
  source.addEventListener("trace",ev=>accept(JSON.parse(ev.data)));
  source.addEventListener("done",async()=>{
    source.close();
    try {
      const state=await api(path+"/result");
      state.events.forEach(accept);
      report=state.report;
      ready=true;
      if (!timer || fast) play();
    } catch (err) { fail(err); }
  });
  source.onerror=()=>{
    $("#connection").textContent=tr("正在恢复本机事件流");
    if (source.readyState===EventSource.CLOSED) fail(Error(tr("连接失败，请重新核查。")));
  };
}
function reset() {
  clearTimeout(timer);
  ready=fast=paused=false;
  timer=report=activeId=null;
  trace=[];queue=[];cursor=0;
  $("#counter").textContent=tr("待开始");
  $("#pause").textContent=tr("暂停");
  $("progress").value=0;
  $("#results").hidden=true;
  for (const id of ["assessment","matrix","questions","requests","review","detail"]) $("#"+id).replaceChildren();
  all("[data-export]").forEach(a=>a.removeAttribute("href"));
  $("#drawer").close();
  $("#count").textContent="";
  $("#conversation").replaceChildren();
  $("#notice").textContent="";
  focusRole({actor:"system",target:"system",payload:{},stage:"done"});
  $("#hubName").textContent=tr("工具箱");
  $("#hubInfo").textContent=tr("按需调用");
}
const demo = () => demos.find(d=>d.case_bundle.case_id===$("#demoCase").value);
function refresh() {
  if (pending) return;
  reset();
  const c=demo()?.case_bundle;
  const media=uploads.some(u=>u.role==="media");
  const full=$("#mode").value==="full_dossier" || ($("#mode").value==="auto" &&
    (records.length>0 || uploads.some(u=>u.role==="document")));
  layout(full,media);
  $("#caseTitle").textContent=(c?c.case_id+"　":"")+($("#title").value||tr("新建案件"));
  $("#connection").textContent=$("#online").checked?tr("已选外部模型"):tr("离线演示");
  const intro=node("div","","intro");
  intro.append(node("span",tr("本次核查")),node("b",full?tr("从笔录到外部卷宗"):tr("仅限案内陈述与可用音视频")),
    node("p",$("#testimony").value||tr("添加陈述，或从左侧选择一个教学案例。")));
  const plan=node("div","","intro");
  plan.append(node("span",tr("核查顺序")),node("p",full?
    tr("先拆出可核对的主张，再从原件提取编号，交给下一位专家查找补充记录。"):
    tr("从初步判断出发，回查原话与发言人，分别列出支持与质疑的依据。")),
    node("em",$("#online").checked?tr("笔录、工具结果与所选画面会发送至已配置服务。"):
    tr("离线模式 · 虚构案例使用教学脚本，自备材料仅作整理与检索。")));
  $("#conversation").append(intro,plan);
}
function files() {
  const list=$("#fileList");
  list.replaceChildren();
  records.forEach((r,i)=>{
    const line=node("div","","file");
    line.append(button("▤  "+r.title,()=>drawer(r.title,r.content)),button("×",()=>{
      records.splice(i,1);files();refresh();
    }));
    list.append(line);
  });
  uploads.forEach((u,i)=>{
    const line=node("div","","file");
    const role=node("select");
    role.setAttribute("aria-label",tr("文件用途"));
    const labels=u.role==="media"?{media:tr("音视频")}:{document:tr("卷宗"),target:tr("陈述"),context:tr("背景")};
    for (const [k,v] of Object.entries(labels)) role.add(new Option(v,k));
    role.value=u.role;
    role.onchange=()=>{u.role=role.value;refresh()};
    line.append(button("▤  "+u.file.name,preview),role,button("×",()=>{uploads.splice(i,1);files();refresh()}));
    list.append(line);
  });
  if (!list.childElementCount) list.append(node("small",tr("可添加笔录、外部卷宗或音视频")));
}
function choose(id) {
  $("#demoCase").value=id;
  const c=demo()?.case_bundle;
  $("#title").value=c ? (uiLanguage === "en" ? caseTitles[c.case_id] : c.title) : "";
  $("#testimony").value=c?.target_segments.map(s=>s.text).join("\n")||"";
  $("#context").value=c?.context_segments.map(s=>s.text).join("\n")||"";
  $("#mode").value="auto";
  $("#gate").checked=false;
  $("#key").value="";
  $("#online").checked=false;
  records=c?[...c.documents]:[];
  uploads=[];
  files();refresh();
}
$("#fresh").onclick=()=>choose("");
$("#demoCase").onchange=e=>choose(e.target.value);
for (const key of ["title","testimony","context","mode","online","gate"]) $("#"+key).oninput=refresh;
$("#attach").onclick=()=>$("#files").click();
$("#files").onchange=e=>{
  for (const file of e.target.files) {
    const media=/[.](mp4|mov|webm|mp3|wav|m4a)$/i.test(file.name);
    uploads.push({file,role:media?"media":"document"});
  }
  e.target.value="";
  files();refresh();
};
const encode=file=>new Promise((resolve,reject)=>{
  const reader=new FileReader();
  reader.onload=()=>resolve(reader.result.split(",")[1]);
  reader.onerror=()=>reject(Error(tr("无法读取文件")));
  reader.readAsDataURL(file);
});
async function collect() {
  const c=demo()?.case_bundle;
  if (uploads.reduce((n,u)=>n+u.file.size,0)>24*1024*1024) throw Error(tr("材料总计请控制在 24 MiB 内。"));
  const testimony=$("#testimony").value.trim(),context=$("#context").value.trim(),title=$("#title").value.trim();
  if (c && !uploads.length && records.length===c.documents.length && (title===c.title || (uiLanguage==="en" && title===caseTitles[c.case_id])) &&
      testimony===c.target_segments.map(s=>s.text).join("\n") && context===c.context_segments.map(s=>s.text).join("\n"))
    return {case_bundle:c,warnings:[]};
  if (!testimony && !uploads.some(u=>u.role==="target")) throw Error(tr("请填写陈述，或将上传文件指定为陈述。"));
  const files=await Promise.all(uploads.map(async u=>({name:u.file.name,role:u.role,base64:await encode(u.file)})));
  return api("cases/parse",{case_id:c?.case_id,title:c && uiLanguage==="en" && title===caseTitles[c.case_id] ? c.title : title,context,testimony,files,documents:records,speaker_role:c?.speaker_role});
}
async function preview() {
  try {
    const {case_bundle:c,warnings}=await collect();
    const rows=[...c.context_segments,...c.target_segments].map(s=>s.ref+" · "+s.speaker+"\n"+s.text);
    const docs=c.documents.map(d=>d.doc_id+" · "+d.title+"\n"+d.content);
    drawer(tr("材料预览"), [...warnings,...rows,...docs,...(c.media_path?[tr("已附音视频")]:[])].join("\n\n"));
  } catch(err) {$("#notice").textContent=err.message}
}
$("#preview").onclick=preview;
function fail(err) {
  controls(false);
  $("#connection").textContent=tr("未完成");
  $("#notice").textContent=err.message;
}
$("#start").onclick=async()=>{
  reset();controls(true);
  $("#connection").textContent=tr("正在整理");
  try {
    const {case_bundle:c,warnings}=await collect();
    if (warnings.length && !confirm(warnings.join("\n")+tr("\n继续使用可用材料？"))) throw Error(tr("请调整材料后再试。"));
    const mode=$("#mode").value;
    const full=mode==="full_dossier" || (mode==="auto" && c.documents.length>0);
    if (full && !c.documents.length) throw Error(tr("联合核查需要至少一份外部卷宗。"));
    layout(full,!!c.media_path);
    const body={case_bundle:c,mode,offline_demo:!$("#online").checked,enable_gating:$("#gate").checked,ui_language:uiLanguage};
    if (!body.offline_demo) {
      body.llm={base_url:$("#endpoint").value,model:$("#model").value,api_key:$("#key").value,api_style:$("#style").value};
      $("#key").value="";
    }
    activeId=(await api("runs",body)).run_id;
    $("#connection").textContent=body.offline_demo?tr("离线核查 · 事件回放"):tr("协作核查中");
    connect(activeId);
  } catch(err) {fail(err)}
};
function item(parent,title,detail) {
  const el=node("div","","item");
  el.append(node("b",title),node("small",detail));
  $(parent).append(el);
}
function render(r) {
  $("#results").hidden=false;
  const a=r.overall_assessment, metrics=r.audit_metrics;
  $("#assessment").replaceChildren(node("b",(metrics.offline_demo?tr("离线演示 · "):"")+
      tr("矛盾支持分 ")+a.deception_support_score+"/100　·　"+metrics.tool_calls+tr(" 次工具调用　·　调阅 ")+metrics.docs_read.length+tr(" 份卷宗")),
      node("p",a.executive_summary),node("small",r.disclaimer));
  for (const id of ["matrix","questions","requests","review"]) $("#"+id).replaceChildren();
  const head=node("div","","claim claim-head");
  for (const title of [tr("来源"),tr("待核主张"),tr("核验结果"),tr("记录与计算")]) head.append(node("span",title));
  $("#matrix").append(head);
  for (const c of r.timeline_claims) {
    const row=node("div","","claim");
    const evidence=node("div");
    for (const id of c.supporting_docs) evidence.append(node("p",tr("支持 · ")+id));
    for (const id of c.contradicting_docs) evidence.append(node("p",tr("冲突 · ")+id));
    for (const check of c.math_checks) evidence.append(node("p",check));
    if (c.verbatim_quotes.length) evidence.append(button(tr("核对引文 ↗"),()=>drawer(c.claim_id,c.verbatim_quotes)));
    if (!evidence.childElementCount) evidence.textContent=tr("待补充");
    row.append(node("b",c.claim_id+" · "+c.source_refs.join(", ")),node("div",c.claim_text),
      node("div",(statusNames[c.status]||c.status)+" · "+c.note),evidence);
    $("#matrix").append(row);
  }
  const s=r.symmetric_audit;
  item("#review",tr("支持"),s.verified_truth_case);
  item("#review",tr("质疑"),s.verified_deception_case);
  item("#review",tr("排除的推断"),s.rejected_overclaims.join(" "));
  for (const q of r.cross_exam_questions) item("#questions",q.question,q.target_claim_id+" · "+q.rationale);
  for (const q of r.missing_evidence_requests) item("#requests",q.item,q.suggested_source+" · "+q.why_needed);
  all("[data-export]").forEach(a=>a.href="/api/runs/"+activeId+"/export?format="+a.dataset.export);
}
async function init() {
  const [health,data]=await Promise.all([api("health"),api("demos")]);
  $("#disclaimer").textContent=uiLanguage === "en" ? health.disclaimer_en : health.disclaimer;
  $("#provider").hidden=!health.allow_provider;
  const caps=health.capabilities;
  $("#caps").textContent=tr("基础文本与 DOCX 可用。")+["pdf","media_audio","media_video"].map(
    (k,i)=>["PDF",tr("声学"),tr("视频")][i]+(caps[k]?" ✓":tr(" 未安装"))).join(" · ");
  demos=data.demos;
  for (const {case_bundle:c} of demos) $("#demoCase").add(new Option(c.case_id+" · "+(uiLanguage === "en" ? caseTitles[c.case_id] : c.title),c.case_id));
  choose("F02");
  controls(false);
}
init().catch(fail);
