const sidebar=document.querySelector('.sidebar');
document.querySelector('.mobile-nav').onclick=()=>{const open=sidebar.classList.toggle('open');document.querySelector('.mobile-nav').setAttribute('aria-expanded',String(open));};
const links=[...document.querySelectorAll('.sidebar nav a')];
links.forEach(link=>link.addEventListener('click',()=>{sidebar.classList.remove('open');document.querySelector('.mobile-nav').setAttribute('aria-expanded','false');}));
document.getElementById('section-search').addEventListener('input',event=>{
 const q=event.target.value.trim().toLowerCase();links.forEach(a=>a.hidden=!a.dataset.title.includes(q));
 document.querySelector('.empty').hidden=links.some(a=>!a.hidden);
});
document.querySelector('.print').onclick=()=>window.print();
document.querySelector('.jump-top').onclick=()=>window.scrollTo({top:0,behavior:'smooth'});
function updateProgress(){const length=document.documentElement.scrollHeight-innerHeight;document.querySelector('.progress').style.width=(length?100*scrollY/length:0)+'%';}
addEventListener('scroll',updateProgress,{passive:true});addEventListener('resize',updateProgress);
if('IntersectionObserver' in window){
 const observer=new IntersectionObserver(entries=>entries.forEach(e=>{if(e.isIntersecting){links.forEach(a=>a.classList.toggle('active',a.hash==='#'+e.target.id));}}),{rootMargin:'-12% 0px -65% 0px'});
 document.querySelectorAll('article h2').forEach(h=>observer.observe(h));
}
document.querySelectorAll('.copy-code').forEach(button=>button.onclick=async()=>{
 const value=button.parentElement.querySelector('pre').innerText;
 try{await navigator.clipboard.writeText(value);button.textContent='Copied';}
 catch(error){const area=document.createElement('textarea');area.value=value;document.body.append(area);area.select();const ok=document.execCommand('copy');area.remove();button.textContent=ok?'Copied':'Select text to copy';}
 setTimeout(()=>button.textContent='Copy',1800);
});
const dialog=document.querySelector('dialog');document.getElementById('close-diagram').onclick=()=>dialog.close();dialog.addEventListener('click',e=>{if(e.target===dialog)dialog.close();});
async function diagrams(){
 const notice=document.getElementById('diagram-status');
 try{
  mermaid.initialize({startOnLoad:false,securityLevel:'strict',theme:'base',fontFamily:'system-ui, sans-serif',themeVariables:{primaryColor:'#e3f3ed',primaryTextColor:'#123747',primaryBorderColor:'#087f83',lineColor:'#668e91',secondaryColor:'#eef5f5',tertiaryColor:'#f7faf9',background:'#ffffff',fontSize:'16px'},flowchart:{htmlLabels:false,useMaxWidth:false},er:{useMaxWidth:false}});
  await mermaid.run({querySelector:'.mermaid'});
  document.querySelectorAll('figure.diagram').forEach(figure=>{
   const svg=figure.querySelector('.diagram-scroll svg');if(!svg)throw new Error('Diagram did not render');
   const viewport=figure.querySelector('.diagram-scroll');
   let factor=1;const fit=()=>{const base=Math.max(880,Math.min(2800,svg.viewBox.baseVal.width),viewport.clientWidth-40);svg.style.width=(base*factor)+'px';svg.style.maxWidth='none';};fit();
   figure.querySelector('.zoom-in').onclick=()=>{factor=Math.min(4,factor+.25);fit();};
   figure.querySelector('.zoom-out').onclick=()=>{factor=Math.max(.5,factor-.25);fit();};
   figure.querySelector('.zoom-reset').onclick=()=>{factor=1;fit();viewport.scrollTo(0,0);};
   figure.querySelector('.expand-diagram').onclick=()=>{
    const clone=svg.cloneNode(true);clone.style.width=Math.max(1200,svg.viewBox.baseVal.width)+'px';
    const host=dialog.querySelector('.dialog-body');host.replaceChildren(clone);
    document.getElementById('dialog-title').textContent=figure.querySelector('strong').textContent;
    dialog.showModal();
   };
   addEventListener('resize',fit);
  });
  document.documentElement.dataset.diagrams='ready';notice.textContent='Diagrams ready · works offline';
 }catch(error){document.documentElement.dataset.diagrams='error';notice.textContent='Diagram rendering unavailable. Original diagram source is included below each diagram.';console.error(error);}
 updateProgress();
}
diagrams();
