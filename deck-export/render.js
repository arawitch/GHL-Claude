const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
(async () => {
  const dir='/home/user/work/export/render', out='/home/user/work/export/png';
  fs.rmSync(out,{recursive:true,force:true}); fs.mkdirSync(out,{recursive:true});
  const files=fs.readdirSync(dir).filter(f=>f.endsWith('.html')).sort();
  const b=await chromium.launch();
  const ctx=await b.newContext({viewport:{width:1920,height:1080}, deviceScaleFactor:2});
  const p=await ctx.newPage();
  const meta=[];
  for (const f of files) {
    await p.goto('file://'+path.join(dir,f),{waitUntil:'load'});
    try{await p.evaluate(()=>document.fonts.ready);}catch(e){}
    await p.waitForTimeout(500);
    const info=await p.evaluate(()=>{
      const s=document.querySelector('section'); const r=s.getBoundingClientRect();
      return {h:Math.ceil(r.height), w:Math.ceil(r.width), bg:getComputedStyle(s).backgroundColor,
        broken:[...document.images].filter(i=>!i.complete||i.naturalWidth===0).length};
    });
    const name=f.replace('.html','.png');
    await p.setViewportSize({width:1920, height:Math.max(1080,info.h)});
    await p.waitForTimeout(250);
    await p.locator('section').screenshot({path:path.join(out,name)});
    meta.push({name, ...info});
    console.log(name, info.w+'x'+info.h, info.bg, info.broken?('BROKEN '+info.broken):'');
  }
  fs.writeFileSync('/home/user/work/export/meta.json', JSON.stringify(meta,null,1));
  await b.close();
})();
