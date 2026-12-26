'use strict';
let viewer=null,pageJob=0;
const sheet=$('pdfSheet'),viewport=$('pdfScroll'),pageImage=$('pdfImage'),mark=$('pdfMark');
function resetPdfViewer(){pageJob++;if(viewer)for(const url of viewer.cache.values())URL.revokeObjectURL(url);viewer=null;
  pageImage.removeAttribute('src');sheet.hidden=true;mark.hidden=true;show('pdfTools',false);$('pageStatus').textContent='';$('pdfDownload').removeAttribute('href');}
function loadPdfViewer(meta,revisions){resetPdfViewer();if(!meta?.pages.length)return;
  viewer={...meta,revisions,page:1,zoom:null,cache:new Map(),project:p.id};$('pdfDownload').href=pdfURL;show('pdfTools',true);void displayPage(1);}
function sizePage(){if(!viewer||!viewport.clientWidth)return;const [w,h]=viewer.pages[viewer.page-1],width=viewer.zoom===null?viewport.clientWidth:w*viewer.zoom;
  sheet.style.width=width+'px';sheet.style.height=width*h/w+'px';}
new ResizeObserver(sizePage).observe(viewport);
async function displayPage(number,box=null){const v=viewer;if(!v)return;const page=Math.max(1,Math.min(v.pages.length,Math.round(number)||1)),job=++pageJob;
  v.page=page;$('pdfPage').value=page;$('pdfPage').max=v.pages.length;$('pdfCount').textContent=`/ ${v.pages.length}`;$('pdfPrev').disabled=page===1;$('pdfNext').disabled=page===v.pages.length;
  sheet.hidden=true;mark.hidden=true;$('pageStatus').textContent=`Loading page ${page}…`;sizePage();
  try{let url=v.cache.get(page);if(!url){const r=await fetch(`/preview/${v.project}/page/${v.token}/${page}`,{method:'POST'});if(!r.ok)throw Error((await r.json()).error||'Cannot display page');const blob=await r.blob();if(job!==pageJob)return;
      url=URL.createObjectURL(blob);v.cache.set(page,url);if(v.cache.size>6){const first=v.cache.keys().next().value;URL.revokeObjectURL(v.cache.get(first));v.cache.delete(first);}}
    if(job!==pageJob)return;pageImage.src=url;pageImage.alt=`Compiled PDF, page ${page} of ${v.pages.length}`;sheet.hidden=false;sizePage();viewport.scrollTop=viewport.scrollLeft=0;$('pageStatus').textContent='';if(box)highlightBox(box,true);
  }catch(e){if(job===pageJob)$('pageStatus').textContent=e.message;}
}
function highlightBox(b,scroll){const [w,h]=viewer.pages[b[0]-1];for(const [prop,val] of [['left',b[3]/w],['top',b[4]/h],['width',b[5]/w],['height',b[6]/h]])mark.style[prop]=val*100+'%';mark.hidden=false;
  if(scroll)mark.scrollIntoView({block:'nearest',inline:'nearest'});}
bind('pdfPrev',()=>displayPage(viewer.page-1));bind('pdfNext',()=>displayPage(viewer.page+1));$('pdfPage').onchange=()=>displayPage(Number($('pdfPage').value));
for(const [id,factor] of [['pdfLess',.8],['pdfMore',1.25]])bind(id,()=>{viewer.zoom=Math.max(.15,Math.min(6,sheet.offsetWidth/viewer.pages[viewer.page-1][0]*factor));sizePage();});
bind('pdfFit',()=>{viewer.zoom=null;sizePage();});
function freshSource(f){if(!viewer||!p.files[f]||viewer.revisions[f]!==p.files[f].revision||drafts[f]?.ops.length){$('status').textContent='The source and PDF do not match. Compile again to synchronize them.';return false;}return true;}
ed.addEventListener('dblclick',()=>{if(!viewer)return;if(revisionSession){$('status').textContent='Return to the current revision to synchronize with the PDF.';return;}if(!freshSource(file))return;
  const line=ed.value.slice(0,ed.selectionStart).split('\n').length;const hits=viewer.boxes.filter(b=>b[1]===file&&b[2]===line);if(!hits.length){$('status').textContent='No typeset location for this source line.';return;}
  const box=hits.find(b=>b[0]===viewer.page)||hits[0];reportKind=null;renderReport();$('status').textContent='';void displayPage(box[0],box);
});
pageImage.addEventListener('dblclick',e=>{if(!viewer)return;const rect=pageImage.getBoundingClientRect(),[w,h]=viewer.pages[viewer.page-1],x=(e.clientX-rect.left)*w/rect.width,y=(e.clientY-rect.top)*h/rect.height;
  let best=null,dist=24**2;for(const b of viewer.boxes){if(b[0]!==viewer.page)continue;const dx=Math.max(0,b[3]-x,x-b[3]-b[5]),dy=Math.max(0,b[4]-y,y-b[4]-b[6]),d=dx*dx+dy*dy;if(d<dist){dist=d;best=b;}}
  if(!best){$('status').textContent='No source location near this point.';return;}const [,f,line]=best;if(!freshSource(f))return;
  show('inspectPanel',false);select(f);const lines=ed.value.split('\n'),start=lines.slice(0,line-1).reduce((n,s)=>n+s.length+1,0);ed.focus();ed.setSelectionRange(start,start+lines[line-1].length);ed.scrollTop=Math.max(0,(line-1)*parseFloat(getComputedStyle(ed).lineHeight)-ed.clientHeight/3);syncCodeScroll();highlightBox(best,false);$('status').textContent=`${f}:${line}`;
});