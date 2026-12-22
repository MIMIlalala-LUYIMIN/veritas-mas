const {spawn}=require('node:child_process');
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs/promises');

async function main(){
  const root=path.resolve(__dirname,'..'),port=Number(process.env.VERITAS_TEST_PORT||18763);
  const output=process.env.VERITAS_TEST_OUTPUT;
  assert(output,'Set VERITAS_TEST_OUTPUT to a local evidence directory outside the release');
  await fs.mkdir(output,{recursive:true});
  const server=spawn(process.env.VERITAS_TEST_PYTHON||'python',['-B','-m','veritas_mas.cli','serve','--port',String(port)],
    {cwd:root,env:{...process.env,PYTHONPATH:path.join(root,'src')},stdio:['ignore','pipe','pipe']});
  let stderr='';server.stderr.on('data',x=>stderr+=x);
  const base=`http://127.0.0.1:${port}`,errors=[],external=[],results=[];
  let browser;
  const summary={started:new Date().toISOString(),network:'Chrome DNS disabled; non-loopback HTTP blocked, loopback SSE allowed',results};
  try{
    let ready=false;
    for(let i=0;i<80;i++){if(server.exitCode!==null)throw Error('server exited: '+stderr);try{ready=(await fetch(base+'/api/health')).ok;if(ready)break}catch{}await new Promise(r=>setTimeout(r,150))}
    assert(ready,'server did not start');
    browser=await chromium.launch({headless:true,channel:'chrome',args:['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--disable-background-networking','--disable-sync','--no-first-run']});
    summary.chromeVersion=browser.version();
    for(const language of ["en","zh"]) for(const [width,height] of [[1366,768],[1920,1080]]){
      const english=language==="en", disclaimer=english?"not legal advice":"不构成法律意见";
      const context=await browser.newContext({viewport:{width,height},acceptDownloads:true,serviceWorkers:'block'});
      const page=await context.newPage();
      await context.route('**/*',route=>{
        const url=new URL(route.request().url());
        if(url.origin===base)return route.continue();
        external.push(url.protocol+'//'+url.hostname);return route.abort();
      });
      page.on('pageerror',e=>errors.push(e.message));
      page.on('console',e=>{if(e.type()==='error')errors.push(e.text())});
      const streams=[];
      page.on('response',r=>{if(r.url().includes('/events?'))streams.push({status:r.status(),type:r.headers()['content-type']})});
      await page.goto(base+"/?lang="+language,{waitUntil:'networkidle'});
      await page.waitForFunction(()=>document.querySelector('#start').disabled===false);
      assert.equal(await page.locator("html").getAttribute("lang"),english?"en":"zh-CN");
      assert.equal(await page.locator("#language").inputValue(),language);
      assert.match(await page.locator("#start").textContent(),english?/Start review/:/开始协作核查/);
      const row={language,viewport:`${width}x${height}`,demos:[],exports:[],custom:[]};results.push(row);
      async function layout(){
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'horizontal overflow');
        const boxes=await page.locator('.agent').evaluateAll(es=>es.map(e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height}}));
        for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++){
          const a=boxes[i],b=boxes[j];assert(!(Math.min(a.x+a.w,b.x+b.w)>Math.max(a.x,b.x)+1 && Math.min(a.y+a.h,b.y+b.h)>Math.max(a.y,b.y)+1),'overlapping role labels');
        }
      }
      async function run(stepping=false){
        await page.click('#start');
        await page.waitForFunction(()=>document.querySelector('#count').textContent.length>0);
        if(stepping){
          await page.click('#pause');
          const before=await page.locator('.message').count();
          await page.waitForTimeout(800);assert.equal(await page.locator('.message').count(),before);
          await page.click('#next');assert.equal(await page.locator('.message').count(),before+1);
          row.pauseAndStep=true;
        }
        await page.click('#skip');
        await page.waitForFunction(expected=>document.querySelector('#connection').textContent===expected,english?'Review complete':'核查完成',{timeout:20000});
        assert(await page.locator('#questions .item').count()>0);
        assert(await page.locator('#requests .item').count()>0);
        await page.click('#auditToggle');
        assert(await page.locator('#drawer').evaluate(e=>e.open));
        const audit=JSON.parse(await page.locator('#detail').innerText());
        assert(audit.report.disclaimer.includes(disclaimer));
        assert.equal(audit.report.audit_metrics.api_calls,0);
        const events=audit.events;
        events.forEach((e,i)=>assert.equal(e.seq,i+1));
        assert(events.some(e=>e.event_type==='handoff'));
        const after=Math.floor(events.length/2);
        const replay=await page.request.get(base+'/api/runs/'+audit.report.run_id+'/events?after_seq='+after);
        assert.equal(replay.status(),200);
        const resumed=(await replay.text()).split('\n').filter(line=>line.startsWith('data: '))
          .map(line=>JSON.parse(line.slice(6))).filter(e=>Number.isInteger(e.seq));
        assert.deepEqual(resumed,events.filter(e=>e.seq>after));
        row.resumeAfterSeq=true;
        await page.click('#close');
        await page.evaluate(()=>scrollTo(0,0));await layout();
        return audit;
      }
      async function clean(){
        assert(await page.locator('#results').isHidden());
        assert.equal(await page.locator('#matrix').innerText(),'');
        assert.equal(await page.locator('[data-export][href]').count(),0);
        await page.click('#auditToggle');
        const a=JSON.parse(await page.locator('#detail').innerText());assert.deepEqual(a.events,[]);assert.equal(a.report,null);
        await page.click('#close');
      }
      for(const id of ['F02','F03','CN01','CN02']){
        await page.selectOption('#demoCase',id);await clean();
        const a=await run(id==='F02');
        const full=id!=='CN02';assert.equal(a.report.mode_used,full?'complementary_route1_route2':'limited_info');
        const tools=a.events.filter(e=>e.event_type==='tool_call').map(e=>e.payload.tool);
        assert.equal(tools.includes('search_archive'),full);
        assert.equal(a.report.case_id,id);
        if(english){
          assert.match(a.report.overall_assessment.executive_summary,/[A-Za-z]{3}/);
          for(const claim of a.report.timeline_claims) assert(!/[\u3400-\u9fff]/.test(claim.note));
          assert(!/[\u3400-\u9fff]/.test(a.report.cross_exam_questions[0].question));
          assert(!/[\u3400-\u9fff]/.test(await page.locator('#route').innerText()));
        }
        row.demos.push({case:id,mode:a.report.mode_used,events:a.events.length,toolCalls:tools.length});
        if(id==='F02'){
          for(const fmt of ['md','html','json']){
            const waiting=page.waitForEvent('download');await page.locator(`[data-export="${fmt}"]`).click();
            const d=await waiting;assert.equal(await d.failure(),null);
            const stream=await d.createReadStream(),chunks=[];for await(const chunk of stream)chunks.push(chunk);
            const text=Buffer.concat(chunks).toString('utf8');assert(text.includes(disclaimer));
            if(fmt==='json')JSON.parse(text);
            await fs.writeFile(path.join(output,`${language}-${width}-report.${fmt}`),text);
            row.exports.push({format:fmt,bytes:Buffer.byteLength(text)});
          }
          await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:path.join(output,`${language}-${width}-light.png`),fullPage:true});
          await page.click('#theme');assert(await page.locator('body').evaluate(e=>e.classList.contains('dark')));
          await page.screenshot({path:path.join(output,`${language}-${width}-dark.png`),fullPage:true});
          await page.click('#theme');row.lightDark=true;
          await page.locator('.message button').first().click();assert(await page.locator('#drawer').evaluate(e=>e.open));await page.click('#close');
        }
      }
      // Starting fresh must discard both bundled records and the completed report.
      await page.selectOption('#demoCase','F02');await page.click('#fresh');await clean();
      assert.equal(await page.locator('#fileList .file').count(),0);
      await page.setInputFiles('#files',{name:'statement.txt',mimeType:'text/plain',buffer:Buffer.from('询问人：何时交接？当事人：周二交接。周三补签。')});
      await page.selectOption('#fileList select','target');
      await page.click('#preview');await page.waitForFunction(()=>document.querySelector('#drawer').open);
      assert.match(await page.locator('#detail').innerText(),/T001/);await page.click('#close');
      let a=await run();assert.equal(a.report.mode_used,'limited_info');assert.deepEqual(a.report.audit_metrics.docs_read,[]);
      assert.equal(a.report.overall_assessment.label,'unresolved');row.custom.push('uploaded transcript auto -> limited_info');
      await page.setInputFiles('#files',{name:'register.txt',mimeType:'text/plain',buffer:Buffer.from('交接登记：周三补签，尚需核实交接时间。')});
      a=await run();assert.equal(a.report.mode_used,'complementary_route1_route2');assert.equal(a.report.overall_assessment.label,'unresolved');
      row.custom.push('uploaded dossier auto -> complementary');
      await page.selectOption('#mode','limited_info');a=await run();assert.deepEqual(a.report.audit_metrics.docs_read,[]);
      assert(!a.events.some(e=>e.payload.tool==='search_archive'));row.custom.push('explicit limited_info excludes attached dossier');
      await page.selectOption('#demoCase','CN02');await clean();assert.equal(await page.locator('#fileList .file').count(),0);
      await page.selectOption('#mode','full_dossier');await page.click('#start');
      await page.waitForFunction(english=>document.querySelector('#notice').textContent.includes(english?'at least one':'至少一份'),english);
      row.emptyDossierRejected=true;row.caseSwitchCleared=true;
      assert(streams.length>=7);assert(streams.every(s=>s.status===200&&s.type.includes('text/event-stream')));
      row.sseConnections=streams.length;
      await page.selectOption('#language',english?'zh':'en');
      await page.waitForFunction(expected=>document.documentElement.lang===expected,english?'zh-CN':'en');
      await page.waitForFunction(()=>!document.querySelector('#start').disabled);
      assert.match(await page.locator('#start').textContent(),english?/开始协作核查/:/Start review/);
      row.languageSwitch=true;
      await context.close();
    }
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    summary.passed=true;
  }catch(e){summary.passed=false;summary.error=e.stack;throw e}
  finally{
    summary.finished=new Date().toISOString();summary.consoleErrors=errors;summary.externalRequests=external;
    await fs.writeFile(path.join(output,'browser_validation.json'),JSON.stringify(summary,null,2));
    if(browser)await browser.close();server.kill();
    console.log(JSON.stringify(summary,null,2));
  }
}
main().catch(e=>{console.error(e);process.exitCode=1});
