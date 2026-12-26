const D=JSON.parse(document.getElementById('data').textContent),NS='http://www.w3.org/2000/svg',tip=document.getElementById('tip');
const el=(p,n,a={},t)=>{const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);if(t!=null)e.textContent=t;p.appendChild(e);return e};
const showTip=(t,x,y)=>{tip.textContent=t;tip.style.opacity=1;const w=tip.offsetWidth,h=tip.offsetHeight;tip.style.left=Math.max(8,Math.min(innerWidth-w-8,x+14))+'px';tip.style.top=(y-h-12<8?y+16:y-h-12)+'px'};
const hideTip=()=>tip.style.opacity=0;
const hot=(n,t)=>{n.setAttribute('tabindex','0');n.setAttribute('aria-label',t);n.onpointermove=e=>showTip(t,e.clientX,e.clientY);n.onpointerleave=hideTip;n.onfocus=()=>{const r=n.getBoundingClientRect();showTip(t,r.left+r.width/2,r.top)};n.onblur=hideTip};
const C={a:'var(--a)',b:'var(--b)',c:'var(--c)'},f2=v=>(v<0?'\u2212':'')+Math.abs(v).toFixed(2),sg=(v,d=3)=>(v<0?'\u2212':'+')+Math.abs(v).toFixed(d);
const ticks=(lo,hi,n)=>{const r=(hi-lo)/n,p=10**Math.floor(Math.log10(r)),s=[1,2,2.5,5,10].find(k=>k*p>=r*.99)*p,o=[];for(let v=Math.ceil(lo/s-1e-9)*s;v<=hi+1e-9;v+=s)o.push(Math.abs(v)<1e-12?0:+v.toFixed(6));return o};
/* lines: series=[{name,c,y[],lo[],hi[],dash}] */
function lines(host,o){const W=Math.max(150,host.clientWidth),H=o.h||210,m={l:38,r:o.right||10,t:10,b:o.xl===undefined?24:38},s=el(host,'svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':o.label});
 const n=o.x.length,X=v=>m.l+(v-o.x[0])/(o.x[n-1]-o.x[0])*(W-m.l-m.r),Y=v=>H-m.b-(v-o.y[0])/(o.y[1]-o.y[0])*(H-m.t-m.b);
 for(const t of ticks(o.y[0],o.y[1],4)){el(s,'line',{x1:m.l,x2:W-m.r,y1:Y(t),y2:Y(t),class:'g'});el(s,'text',{x:m.l-7,y:Y(t)+4,'text-anchor':'end',class:'m'},String(t).replace('-','\u2212'))}
 for(const t of o.xt||[o.x[0],o.x[n-1]])el(s,'text',{x:X(t),y:H-m.b+17,'text-anchor':t==o.x[0]?'start':t==o.x[n-1]?'end':'middle',class:'m'},t);
 if(o.xl)el(s,'text',{x:(W+m.l)/2,y:H-4,'text-anchor':'middle',class:'m'},o.xl);
 for(const q of o.s)if(q.lo)el(s,'path',{d:'M'+q.hi.map((v,i)=>X(o.x[i])+','+Y(v)).join('L')+'L'+q.lo.map((v,i)=>X(o.x[i])+','+Y(v)).reverse().join('L')+'Z',fill:C[q.c],opacity:.13});
 for(const q of o.s){el(s,'path',{d:'M'+q.y.map((v,i)=>X(o.x[i])+','+Y(v)).join('L'),fill:'none',stroke:C[q.c],'stroke-width':2,'stroke-linejoin':'round','stroke-linecap':'round',...(q.dash?{'stroke-dasharray':'5 4'}:{})});if(o.dots)q.y.forEach((v,i)=>el(s,'circle',{cx:X(o.x[i]),cy:Y(v),r:4,fill:C[q.c],stroke:'var(--bg)','stroke-width':2}))}
 const cur=el(s,'line',{y1:m.t,y2:H-m.b,stroke:'var(--mute)',opacity:0}),z=el(s,'rect',{x:m.l,y:0,width:W-m.l-m.r,height:H-m.b,fill:'transparent',tabindex:0,'aria-label':o.label+' Use arrow keys to read values.'});let I=n-1;
 const at=(i,x,y)=>{I=i;cur.setAttribute('x1',X(o.x[i]));cur.setAttribute('x2',X(o.x[i]));cur.setAttribute('opacity',.5);showTip(`${o.xn||'generation'} ${o.x[i]}\n`+o.s.map(q=>`${q.name} ${f2(q.y[i])}`+(q.lo?` (${f2(q.lo[i])} to ${f2(q.hi[i])})`:'')).join('\n'),x,y)},off=()=>{hideTip();cur.setAttribute('opacity',0)};
 z.onpointermove=e=>{const r=s.getBoundingClientRect(),v=(e.clientX-r.left)*W/r.width;let b=0;o.x.forEach((q,i)=>{if(Math.abs(X(q)-v)<Math.abs(X(o.x[b])-v))b=i});at(b,e.clientX,e.clientY)};z.onpointerleave=off;z.onblur=off;
 const k=()=>{const r=s.getBoundingClientRect();at(I,r.left+X(o.x[I])*r.width/W,r.top+30)};z.onfocus=k;z.onkeydown=e=>{const d={ArrowLeft:-1,ArrowRight:1}[e.key];if(d){e.preventDefault();I=Math.max(0,Math.min(n-1,I+d));k()}}}
/* horizontal dot plot: rows=[{name,pts:[{v,lo,hi,c,name,hollow}]}] */
function dots(host,o){const W=Math.max(280,host.clientWidth),nar=W<520,L=nar?6:o.left||170,rh=nar?52:o.rh||36,H=o.rows.length*rh+44,s=el(host,'svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'group','aria-label':o.label}),X=v=>L+8+(v-o.x[0])/(o.x[1]-o.x[0])*(W-L-26);
 for(const t of ticks(o.x[0],o.x[1],nar?4:6)){el(s,'line',{x1:X(t),x2:X(t),y1:4,y2:H-38,class:'g',...(t==0&&o.zero?{style:'stroke:var(--mute)'}:{})});el(s,'text',{x:X(t),y:H-22,'text-anchor':'middle',class:'m'},String(t).replace('-','\u2212'))}
 el(s,'text',{x:L+8,y:H-4,class:'m'},o.xl);
 o.rows.forEach((r,i)=>{const y=i*rh+(nar?36:rh/2+4);el(s,'text',nar?{x:L+2,y:y-16}:{x:L-10,y:y+4,'text-anchor':'end'},r.name);
  r.pts.forEach(p=>{if(p.lo!=null)el(s,'line',{x1:X(Math.max(o.x[0],p.lo)),x2:X(Math.min(o.x[1],p.hi)),y1:y,y2:y,stroke:C[p.c],'stroke-width':2,'stroke-linecap':'round'});
   const g=el(s,'circle',{cx:X(p.v),cy:y,r:5.5,fill:p.hollow?'var(--bg)':C[p.c],stroke:p.hollow?C[p.c]:'var(--bg)','stroke-width':2});hot(g,`${r.name}\n${p.name} ${o.sign?sg(p.v):f2(p.v)}`+(p.lo!=null?`\n95% interval ${o.sign?sg(p.lo):f2(p.lo)} to ${o.sign?sg(p.hi):f2(p.hi)}`:''))})})}
const key=(host,ks)=>{const d=document.createElement('div');d.className='key';for(const[c,n,h]of ks){const s=document.createElement('span'),i=document.createElement('i');i.style.background=h?'transparent':C[c];if(h)i.style.border='2px solid '+C[c];s.append(i,n);d.append(s)}host.append(d)};
const cell=(host,t)=>{const d=document.createElement('div'),h=document.createElement('h5');h.textContent=t;d.append(h);host.append(d);return d};
const multi=host=>{const d=document.createElement('div');d.className='multi';host.append(d);return d};
const FIG={
 curves(h){key(h,[['a','improver updates itself'],['c','improver frozen at the start']]);const m=multi(h);const q=D.curves.map(w=>cell(m,'G = '+w.G));D.curves.forEach((w,i)=>lines(q[i],{x:w.x,y:[1.2,2.5],xl:'generation',xt:[0,10,20,30],label:`Capability by generation at G ${w.G}, recursive against frozen.`,s:[{name:'recursive',c:'a',...w.recursive},{name:'frozen',c:'c',...w.frozen}]}))},
 swap(h){key(h,[['a','on the starting optimizer'],['b','on the generation 10 optimizer']]);const m=multi(h);const q=D.swap.map(w=>cell(m,'G = '+w.G));D.swap.forEach((w,i)=>lines(q[i],{x:[0,2,5,10],y:[0,1],xl:'age of the improver',xt:[0,2,5,10],xn:'improver from generation',dots:1,label:`Gain by improver age at G ${w.G}.`,s:[{name:'starting optimizer',c:'a',y:w.first},{name:'generation 10 optimizer',c:'b',y:w.last}]}))},
 adv(h){key(h,[['a','measured, 64 lineages'],['b','forecast, constant law',1],['c','forecast, headroom law',1]]);dots(h,{x:D.adv.range,zero:1,sign:1,left:90,xl:'recursive minus frozen capability, generations 1 to 30',label:'Advantage of recursion by world',rows:D.adv.rows.map(r=>({name:'G = '+r.G,pts:[{v:r.constant,c:'b',hollow:1,name:'constant law'},{v:r.headroom,c:'c',hollow:1,name:'headroom law'},{v:r.v,lo:r.lo,hi:r.hi,c:'a',name:'measured'}]}))})},
 foreign(h){dots(h,{x:D.foreign.range,zero:1,sign:1,left:90,xl:'extra gain from a generation 10 improver over the original',label:'Foreign programs',rows:D.foreign.rows.map(r=>({name:'G = '+r.G,pts:[{v:r.v,lo:r.lo,hi:r.hi,c:'a',name:'extra gain'}]}))})},
 evolve(h){key(h,[['a','tuned by the current champion'],['c','same rewrite, tuned by the original']]);dots(h,{x:D.evolve.range,left:190,xl:'capability after tuning, higher is better',label:'Rewrites by tuner',rows:D.evolve.rows.map(r=>({name:r.name,pts:[{v:r.v0,c:'c',name:'original as tuner'},{v:r.champ,c:'a',name:'champion as tuner'}]}))})},
 champ(h){lines(h,{x:D.champ.x,y:D.champ.range,xl:'self-tuning and promotion steps',xn:'step',xt:D.champ.xt,h:280,label:'Capability of the reigning program',s:[{name:'capability',c:'a',y:D.champ.y}]})},
 exam(h){key(h,[['a','from the loop'],['c','standard optimizers']]);const m=multi(h);m.style.gridTemplateColumns='repeat(auto-fit,minmax(290px,1fr))';const q=D.exam.map(p=>cell(m,p.name));D.exam.forEach((p,i)=>dots(q[i],{x:p.range,left:125,rh:30,xl:'digits of error removed',label:p.name,rows:p.rows.map(r=>({name:r.name,pts:[{v:r.v,lo:r.lo,hi:r.hi,c:r.ours?'a':'c',name:'mean'}]}))}))},
 claims(h){key(h,[['b','claimed by the search'],['a','true, on fresh tasks']]);dots(h,{x:D.claims.range,left:210,xl:'capability at generation 30',label:'Claimed against true capability',rows:D.claims.rows.map(r=>({name:r.name,pts:[{v:r.claimed,c:'b',name:'claimed'},{v:r.true,c:'a',name:'true'}]}))})}
};
function draw(){document.querySelectorAll('[data-fig]').forEach(h=>{h.textContent='';if(FIG[h.dataset.fig])FIG[h.dataset.fig](h)})}
let W0=0;addEventListener('resize',()=>{if(innerWidth!==W0){W0=innerWidth;draw();sim()}});
/* hero: x' = exp((r-1)x), difficulty scaled to 1 */
const R=document.getElementById('ratio'),S=document.getElementById('sim');
function sim(){const r=+R.value,W=Math.max(280,S.clientWidth),H=300;S.textContent='';S.setAttribute('viewBox',`0 0 ${W} ${H}`);const T=10,X=t=>34+t/T*(W-44),Y=v=>H-30-v/12*(H-48);
 const path=q=>{let d='';for(let i=0;i<=400;i++){const t=T*i/400,k=1-q,v=Math.abs(k)<1e-6?t:1+k*t<=0?99:Math.log(1+k*t)/k;if(v>12){d+=`L${X(t)},${Y(12)}`;break}d+=(i?'L':'M')+X(t)+','+Y(v)}return d};
 el(S,'line',{x1:34,x2:W-10,y1:H-30,y2:H-30,stroke:'#fff',opacity:.45});
 const tx=(x,y,t,a='start')=>el(S,'text',{x,y,'text-anchor':a,style:'fill:#fff'},t);
 el(S,'path',{d:path(1),fill:'none',stroke:'#fff',opacity:.5,'stroke-width':1.5,'stroke-dasharray':'6 4'});tx(X(8.1),Y(8.1)+22,'ratio 1');
 el(S,'path',{d:path(r),fill:'none',stroke:'#fff','stroke-width':3,'stroke-linecap':'round'});tx(34,H-10,'start');tx(W-10,H-10,'time','end');tx(34,14,'capability');
 document.getElementById('rv').textContent=(r<0?'\u2212':'')+Math.abs(r).toFixed(2);R.setAttribute('aria-valuetext','feedback ratio '+r.toFixed(2));
 document.getElementById('rt').textContent=r>1.005?`Runs away. In this equation capability reaches infinity at time ${(1/(r-1)).toFixed(1)}. Real systems hit something first.`:r>.995?'Balanced. Better tools exactly cancel harder problems, so progress is steady.':r>.3?'The loop helps and still slows down. Each step is harder by more than the improver got better.':D.heroNote}
R.oninput=sim;W0=innerWidth;draw();sim();document.fonts&&document.fonts.ready.then(draw);
