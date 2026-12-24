// Cartoon stage: a character, rooms, fire, and a camera that never stands still. World = 1080 x 1920.
const W=1080,H=1920,INK='#1c1330',TAU=Math.PI*2;
const cv=document.createElement('canvas');cv.width=W;cv.height=H;const c=cv.getContext('2d');document.body.append(cv);
const cl=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)),mix=(a,b,k)=>a+(b-a)*k;
const io=k=>{k=cl(k);return k*k*(3-2*k)},out=k=>1-(1-cl(k))**3,back=k=>{k=cl(k)-1;return 1+2.7*k**3+1.7*k**2};
const at=(t,a,d=.35)=>cl((t-a)/d),wob=(t,f=1,p=0)=>Math.sin(t*f*TAU+p);
const rnd=n=>{const x=Math.sin(n*127.1+31.7)*43758.5453;return x-Math.floor(x)};
const hit=(t,a,d=.5)=>t<a?0:Math.exp(-(t-a)/d*4); // a knock that dies away
function P(fill,line=9,f){c.beginPath();f();if(fill){c.fillStyle=fill;c.fill()}if(line){c.lineWidth=line;c.strokeStyle=INK;c.lineJoin=c.lineCap='round';c.stroke()}}
const rr=(x,y,w,h,r,fill,l=9)=>P(fill,l,()=>c.roundRect(x,y,w,h,r));
const el=(x,y,a,b,fill,l=9,r=0)=>P(fill,l,()=>c.ellipse(x,y,Math.abs(a),Math.abs(b),r,0,TAU));
const poly=(pts,fill,l=9)=>P(fill,l,()=>{pts.forEach((p,i)=>i?c.lineTo(...p):c.moveTo(...p));c.closePath()});
const grad=(x0,y0,x1,y1,...s)=>{const g=c.createLinearGradient(x0,y0,x1,y1);s.forEach((q,i)=>g.addColorStop(i/(s.length-1),q));return g};
const glow=(x,y,r,col,a=1)=>{const g=c.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,col);g.addColorStop(1,col[0]=='#'?col+'00':col.replace(/,[\d. ]+\)$/,',0)'));c.save();c.globalAlpha*=a;c.fillStyle=g;c.fillRect(x-r,y-r,2*r,2*r);c.restore()};
const G=(x,y,s,r,f)=>{c.save();c.translate(x,y);c.rotate(r||0);Array.isArray(s)?c.scale(...s):c.scale(s,s);f();c.restore()};
// camera: look at (x,y) in the middle of the upper picture, zoom z, shake in px
function cam(x,y,z,sh=0,t=0,r=0){c.translate(W/2+sh*wob(t,13)*.9+sh*wob(t,21,1)*.5,800+sh*wob(t,17,2));c.rotate(r+sh*wob(t,11)/2600);c.scale(z,z);c.translate(-x,-y)}
function limb(x1,y1,x2,y2,bend,w,col){ // arm or leg as a bent tube
  const mx=(x1+x2)/2+(y2-y1)*bend,my=(y1+y2)/2-(x2-x1)*bend;
  for(const [lw,s] of [[w+16,INK],[w,col]]){c.beginPath();c.moveTo(x1,y1);c.quadraticCurveTo(mx,my,x2,y2);c.lineWidth=lw;c.strokeStyle=s;c.lineCap='round';c.stroke()}}
const SKIN='#ffc9a0',HOOD='#18b3a6',HOOD2='#0f8c86',JEANS='#3b4fa8',HAIR='#5a2d1e';
// face: {eyes:'wide|shut|half|dead|sq', look:[x,y], mouth:'o|scream|flat|smile|grit|wob|puff', brow:-1..1, sweat, t}
function head(x,y,s,f={}){G(x,y,s,f.tilt||0,()=>{const t=f.t||0,L=f.look||[0,0],sk=f.skin||SKIN;
  const sq=f.squash||0;c.scale(1+sq*.12,1-sq*.12);
  P(HAIR,9,()=>{c.ellipse(0,-34,152,140,0,Math.PI*.93,Math.PI*2.07)});
  el(-140,18,26,34,sk);el(140,18,26,34,sk);
  P(sk,9,()=>{c.moveTo(-136,-20);c.bezierCurveTo(-140,-150,140,-150,136,-20);c.bezierCurveTo(140,110,72,152,0,152);c.bezierCurveTo(-72,152,-140,110,-136,-20)});
  if(f.puff){el(-92,84,46*f.puff,42*f.puff,sk,7);el(92,84,46*f.puff,42*f.puff,sk,7);c.fillStyle=sk;c.fillRect(-90,44,180,80)}
  if(f.red){c.save();c.globalAlpha=f.red*.75;el(0,30,118,108,'#ff3b30',0);c.restore()}
  P(HAIR,9,()=>{c.moveTo(-146,-26);c.quadraticCurveTo(-158,-190,0,-184);c.quadraticCurveTo(158,-190,146,-26);c.quadraticCurveTo(118,-86,70,-92);c.quadraticCurveTo(52,-60,22,-98);c.quadraticCurveTo(-10,-54,-42,-100);c.quadraticCurveTo(-70,-58,-92,-88);c.quadraticCurveTo(-126,-76,-146,-26)});
  if(!f.neat)P(HAIR,9,()=>{c.moveTo(-26,-180);c.quadraticCurveTo(-46,-240+8*wob(t,1.3),-4,-236);c.quadraticCurveTo(10,-218,22,-182)});
  const e=f.eyes||'open',ey=6,r=e=='wide'?46:38,bl=(e=='open')&&((t+.6)%2.9<.12);
  for(const d of [-1,1]){const ex=d*56;
    if(e=='shut'||bl){P(null,10,()=>{c.moveTo(ex-32,ey+4);c.quadraticCurveTo(ex,ey+26,ex+32,ey+4)});continue}
    if(e=='sq'){P(null,11,()=>{c.moveTo(ex-d*26,ey-20);c.lineTo(ex+d*22,ey+3);c.moveTo(ex-d*26,ey+26);c.lineTo(ex+d*22,ey+3)});G(0,0,1,0,()=>{});continue}
    el(ex,ey,r*.92,r*1.08,'#fff',8);
    if(f.fire){glow(ex,ey+14,44,'#ff8a00',.9)}
    const pr=e=='wide'?13:19;el(ex+L[0]*18,ey+L[1]*20,pr,pr,'#1c1330',0);el(ex+L[0]*18-5,ey+L[1]*20-6,5,5,'#fff',0);
    if(e=='half'){c.save();c.beginPath();c.ellipse(ex,ey,r*.92+1,r*1.08+1,0,0,TAU);c.clip();c.fillStyle=sk;c.fillRect(ex-60,ey-60,120,54+(f.lid||0)*60);c.restore();P(null,8,()=>{c.moveTo(ex-34,ey-6+(f.lid||0)*60);c.lineTo(ex+34,ey-6+(f.lid||0)*60)})}
    if(f.brow!=null)P(null,14,()=>{const b=f.brow;c.moveTo(ex-d*30,ey-62+b*20-(e=='wide'?12:0));c.lineTo(ex+d*32,ey-62-b*20-(e=='wide'?12:0))})}
  P(null,8,()=>{c.moveTo(-6,40);c.quadraticCurveTo(12,52,-4,58)});
  const m=f.mouth||'flat',my=96;
  if(m=='o')el(0,my,20+3*wob(t,3),26,'#6b1226',8);
  if(m=='scream'){const o=1+.06*wob(t,9);P('#6b1226',9,()=>c.roundRect(-52*o,my-30,104*o,74*o,34));el(0,my+34,30,14,'#ff6b81',0);rr(-34,my-27,68,14,5,'#fff',0)}
  if(m=='flat')P(null,9,()=>{c.moveTo(-28,my);c.lineTo(28,my)});
  if(m=='smile')P('#6b1226',9,()=>{c.moveTo(-46,my-16);c.quadraticCurveTo(0,my+60,46,my-16);c.closePath()});
  if(m=='smirk')P(null,9,()=>{c.moveTo(-34,my+4);c.quadraticCurveTo(10,my+18,42,my-14)});
  if(m=='grit'){rr(-48,my-18,96,36,14,'#fff',9);P(null,5,()=>{for(let i=-2;i<3;i++){c.moveTo(i*18,my-16);c.lineTo(i*18,my+16)}c.moveTo(-46,my);c.lineTo(46,my)})}
  if(m=='wob')P(null,9,()=>{c.moveTo(-44,my+4);for(let i=0;i<=8;i++)c.lineTo(-44+i*11,my+(i%2?9:-7)+3*wob(t,5,i))});
  if(f.sweat)for(let i=0;i<3;i++){const k=(t*.9+i/3)%1;G([-120,124,96][i],-60+k*120,1-k*.3,0,()=>P('#7fd8ff',5,()=>{c.moveTo(0,-20);c.quadraticCurveTo(18,8,0,14);c.quadraticCurveTo(-18,8,0,-20)}))}
  if(f.soot){c.save();c.globalAlpha=.5*f.soot;el(-60,60,44,26,'#222',0);el(70,-20,36,24,'#222',0);el(20,120,40,18,'#222',0);c.restore()}
})}
// body standing with feet at (x,y); arms: L,R = [handx,handy,bend] from the shoulders
function guy(x,y,s,o={}){G(x,y,s,o.lean||0,()=>{const t=o.t||0,b=6*wob(t,.6);
  const wl=o.walk?wob(t,2.2):0;
  limb(-44,-250,-52+wl*90,-20-Math.max(0,wl)*40,.06,58,JEANS);limb(44,-250,52-wl*90,-20-Math.max(0,-wl)*40,-.06,58,JEANS);
  el(-66+wl*90,-10-Math.max(0,wl)*40,54,26,'#fff');el(66-wl*90,-10-Math.max(0,-wl)*40,54,26,'#fff');
  const A=o.arms||[[-150,-250,.2],[150,-250,-.2]];
  if(o.behind){limb(-92,-450+b,A[0][0],A[0][1]+b,A[0][2],50,HOOD2);el(A[0][0],A[0][1]+b,34,34,SKIN)}
  P(HOOD,9,()=>{c.moveTo(-104,-490+b);c.quadraticCurveTo(0,-540+b,104,-490+b);c.quadraticCurveTo(128,-330,112,-226);c.quadraticCurveTo(0,-196,-112,-226);c.quadraticCurveTo(-128,-330,-104,-490+b)});
  P(HOOD2,8,()=>{c.moveTo(-62,-232);c.lineTo(-46,-318);c.lineTo(46,-318);c.lineTo(62,-232);c.closePath()});
  P(null,6,()=>{c.moveTo(-22,-500+b);c.lineTo(-24,-430+b);c.moveTo(22,-500+b);c.lineTo(20,-420+b)});
  head((o.hx||0),-640+b+(o.hy||0),1,{t,...o.face});
  for(const i of o.behind?[1]:[0,1]){const d=i?1:-1;limb(d*92,-450+b,A[i][0],A[i][1]+b,A[i][2],50,HOOD);el(A[i][0],A[i][1]+b,34,34,SKIN);if(A[i][3])G(A[i][0],A[i][1]+b,1,0,A[i][3])}
})}
function flame(x,y,w,h,t,n=0){ // one tongue
  for(const [k,col] of [[1,'#ff3d1f'],[.74,'#ff8a1c'],[.46,'#ffd83b'],[.22,'#fff6c9']]){const hh=h*k*(1+.12*wob(t,3.1,n)+.08*wob(t,5.3,n*2)),ww=w*k**.7,sw=w*.24*wob(t,1.9,n*1.7);
    P(col,k==1?9:0,()=>{c.moveTo(x-ww/2,y);c.bezierCurveTo(x-ww*.72,y-hh*.42,x-ww*.1+sw*.4,y-hh*.5,x+sw,y-hh);c.bezierCurveTo(x+ww*.18+sw*.4,y-hh*.55,x+ww*.72,y-hh*.36,x+ww/2,y);c.quadraticCurveTo(x,y+ww*.16,x-ww/2,y)})}}
function fire(x,y,w,h,t){for(const [d,k] of [[-.34,.62],[.34,.68],[-.17,.86],[.18,.8],[0,1]])flame(x+d*w,y,w*.42*(.8+.3*k),h*k,t+d*3,d*9);}
function smoke(x,y,t,n=6,col='#6b6478',s=1){for(let i=0;i<n;i++){const k=(t*.45+i/n)%1;c.save();c.globalAlpha=.55*(1-k);el(x+Math.sin(i*2+k*4)*60*s,y-k*420*s,(40+70*k)*s,(36+60*k)*s,col,0);c.restore()}}
function ball(x,y,r,t,seed=1){ // cartoon explosion
  for(const [k,col] of [[1,'#d92612'],[.8,'#ff7a1a'],[.56,'#ffcf33'],[.3,'#fffbe0']])P(col,k==1?11:0,()=>{const n=16;for(let i=0;i<=n;i++){const a=i/n*TAU+t*.25,q=r*k*(1+.13*wob(t,2.3,i*2.1+seed)+(i%2?.12:-.06));const px=x+Math.cos(a)*q,py=y+Math.sin(a)*q;i?c.quadraticCurveTo(x+Math.cos(a-.2)*q*1.16,y+Math.sin(a-.2)*q*1.16,px,py):c.moveTo(px,py)}})}
function drops(x,y,t,n,v,o={}){for(let i=0;i<n;i++){const a=-Math.PI*(o.a0??.08)-rnd(i)*Math.PI*(o.a1??.84),q=v*(.5+rnd(i+50)*.8),px=x+Math.cos(a)*q*t,py=y+Math.sin(a)*q*t+(o.g??900)*t*t;const s=.5+rnd(i+9)*.8;
  if(o.fire){flame(px,py,46*s,96*s,t+i,i)}else el(px,py,15*s,19*s,o.col||'#4cc3ff',6)}}
function plush(x,y,s,t){G(x,y,s,.05*wob(t,.5),()=>{for(let i=-2;i<3;i++)limb(i*16,20,i*30,62+4*wob(t,.7,i),.2*i,16,'#ff7d8f');el(0,-14,52,50,'#ff7d8f',7);el(-18,-12,11,14,'#fff',5);el(18,-12,11,14,'#fff',5);el(-16,-10,5,6,INK,0);el(20,-10,5,6,INK,0);P(null,5,()=>{c.arc(0,8,10,.2,2.9)})})}
function kitchen(t,o={}){
  c.fillStyle=o.dark?'#3a2434':'#ffe2ae';c.fillRect(-1200,-900,3500,2400);
  c.strokeStyle=o.dark?'#4b3046':'#f4cd8c';c.lineWidth=7;for(let i=-10;i<24;i++){c.beginPath();c.moveTo(i*110,150);c.lineTo(i*110,1140);c.stroke()}for(let j=1;j<11;j++){c.beginPath();c.moveTo(-1200,40+j*110);c.lineTo(2300,40+j*110);c.stroke()}
  for(const x of [-420,1010]){rr(x,-120,480,420,16,o.dark?'#5d3a63':'#e8743b');rr(x+30,-90,200,360,10,o.dark?'#6b4571':'#f28a4f',7);rr(x+250,-90,200,360,10,o.dark?'#6b4571':'#f28a4f',7);el(x+212,210,10,10,'#fff',6);el(x+268,210,10,10,'#fff',6)}
  poly([[330,-200],[750,-200],[750,60],[900,220],[180,220],[330,60]],o.dark?'#7b7890':'#cfd6e4');rr(170,212,740,44,10,o.dark?'#65627a':'#aab4c8');
  rr(-1200,1140,3500,60,6,o.dark?'#7a5540':'#a8653a');rr(-1200,1200,3500,1000,0,o.dark?'#4a2f52':'#d95f2e');
  rr(190,1130,700,900,18,o.dark?'#b9bccb':'#f4f6fb');rr(230,1290,620,420,20,'#3c3a52');rr(190,1112,700,34,10,'#2b2840');
  for(let i=0;i<4;i++)el(300+i*160,1216,30,30,'#ff5a4f');
  plush(1130,1080,1.1,t);
}
function pan(x,y,s,f){G(x,y,s,0,()=>{rr(150,-46,330,38,18,'#2b2840');P('#4a4763',10,()=>{c.moveTo(-210,-66);c.lineTo(210,-66);c.quadraticCurveTo(196,16,150,20);c.lineTo(-150,20);c.quadraticCurveTo(-196,16,-210,-66)});if(f)f()})}
function lid(x,y,s,r=0){G(x,y,s,r,()=>{P('#c9d1e2',10,()=>{c.moveTo(-226,0);c.quadraticCurveTo(-190,-104,0,-108);c.quadraticCurveTo(190,-104,226,0);c.closePath()});el(0,-124,34,24,'#2b2840');P(null,7,()=>{c.moveTo(-140,-44);c.quadraticCurveTo(-110,-74,-50,-82)})})}
function glass(k,wat=1){P('rgba(214,242,255,.75)',8,()=>{c.moveTo(-40,-60);c.lineTo(40,-60);c.lineTo(30,60);c.lineTo(-30,60);c.closePath()});if(wat>0)P('#4cc3ff',0,()=>{c.moveTo(-35+4*(1-wat),-44+80*(1-wat));c.lineTo(35-4*(1-wat),-44+80*(1-wat));c.lineTo(26,54);c.lineTo(-26,54);c.closePath()})}
function big(txt,x,y,s,col='#fff',r=0,line=26){if(s>5)G(x,y,1,r,()=>{c.font=`900 ${s}px "Arial Black", Inter, "Liberation Sans", Arial, sans-serif`;c.textAlign='center';c.textBaseline='middle';c.lineJoin='round';c.lineWidth=line;c.strokeStyle=INK;c.strokeText(txt,0,0);c.fillStyle=col;c.fillText(txt,0,0)})}
function speed(t,col='rgba(255,255,255,.5)',n=26,x=540,y=800){c.save();c.strokeStyle=col;for(let i=0;i<n;i++){const a=i/n*TAU+rnd(i+Math.floor(t*12))*.2,r=560+rnd(i+Math.floor(t*12)*7)*260;c.lineWidth=5+rnd(i)*12;c.beginPath();c.moveTo(x+Math.cos(a)*r,y+Math.sin(a)*r*1.3);c.lineTo(x+Math.cos(a)*1700,y+Math.sin(a)*2100);c.stroke()}c.restore()}
const vig=(a,col='0,0,0')=>{const g=c.createRadialGradient(540,860,320,540,860,1150);g.addColorStop(0,`rgba(${col},0)`);g.addColorStop(1,`rgba(${col},${a})`);c.fillStyle=g;c.fillRect(0,0,W,H)};
// film: SHOTS[i](t, T, p, word) ; word('steam') = when that word is said in this line
const SHOTS=[];let TL;
window.start=tl=>{TL=tl};
window.frame=(n,quiet)=>{const T=n/30;let i=TL.findIndex(l=>T<l.end);if(i<0)i=TL.length-1;const l=TL[i];let k=i,t=T-l.start;if(i>=SHOTS.length){k=SHOTS.length-1;t=T-TL[k].start}
  const L=TL[k],word=(w,d=0)=>{const q=L.words.find(z=>z[0].toLowerCase().replace(/[^a-z']/g,'').startsWith(w));return q?q[1]-L.start:d};
  c.setTransform(1,0,0,1,0,0);c.globalAlpha=1;c.globalCompositeOperation='source-over';c.fillStyle='#000';c.fillRect(0,0,W,H);
  c.save();SHOTS[k](t,T,cl(t/(L.end-L.start)),word);c.restore();return quiet||cv.toDataURL('image/jpeg',.9)};
