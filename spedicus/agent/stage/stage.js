// Cartoon stage: a character, rooms, fire, and a camera that never stands still. World = 1080 x 1920.
const W=1080,H=1920,INK='#1c1330',TAU=Math.PI*2;
const cv=document.createElement('canvas');cv.width=W;cv.height=H;let c=cv.getContext('2d');document.body.append(cv);
const cl=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)),mix=(a,b,k)=>a+(b-a)*k;
const io=k=>{k=cl(k);return k*k*(3-2*k)},out=k=>1-(1-cl(k))**3,back=k=>{k=cl(k)-1;return 1+2.7*k**3+1.7*k**2};
const at=(t,a,d=.35)=>cl((t-a)/d),wob=(t,f=1,p=0)=>Math.sin(t*f*TAU+p);
const rnd=n=>{const x=Math.sin(n*127.1+31.7)*43758.5453;return x-Math.floor(x)};
const hit=(t,a,d=.5)=>t<a?0:Math.exp(-(t-a)/d*4); // a knock that dies away
// The place behind the actors is drawn with a softer pen, and darker at night, so that the actors stand out from it.
let PEN=INK,DARK=0;const DIM={};
const shade=q=>!DARK||typeof q!='string'||q[0]!='#'||q.length!=7?q:DIM[q]||=(n=>`rgb(${[(n>>16)*.36+16|0,(n>>8&255)*.36+14|0,(n&255)*.5+40|0]})`)(parseInt(q.slice(1),16));
const lit=f=>{const k=DARK;DARK=0;f();DARK=k}; // lamps, screens and windows do not get dark
const area=(x,y,w,h,q)=>{c.fillStyle=shade(q);c.fillRect(x,y,w,h)};
// What never moves in a place is painted once and kept: a rich backdrop costs no more time than a bare one.
const KEPT=new Map(),LEFT=140,WIDE=1360,HIGH=2200;
function still(name,d,f){const key=name+(d?1:0);let q=KEPT.get(key);if(!q){if(KEPT.size>3)KEPT.delete(KEPT.keys().next().value);
    q=document.createElement('canvas');q.width=WIDE*1.2;q.height=HIGH*1.2;const was=c;c=q.getContext('2d');c.scale(1.2,1.2);c.translate(LEFT,LEFT);f();c=was;KEPT.set(key,q)}
  c.drawImage(q,-LEFT,-LEFT,WIDE,HIGH)}
function P(fill,line=9,f){c.beginPath();f();if(fill){c.fillStyle=shade(fill);c.fill()}if(line){c.lineWidth=line;c.strokeStyle=PEN;c.lineJoin=c.lineCap='round';c.stroke()}}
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
  for(const [lw,s] of [[w+(PEN==INK?16:10),PEN],[w,shade(col)]]){c.beginPath();c.moveTo(x1,y1);c.quadraticCurveTo(mx,my,x2,y2);c.lineWidth=lw;c.strokeStyle=s;c.lineCap='round';c.stroke()}}
const SKIN='#ffc9a0';
// Who is who: hair, skin and clothes. wear: hoodie, dress, shirt, cardigan, tee, jacket or suit.
const LOOKS={
  you:{hair:'#5a2d1e',top:'#18b3a6',top2:'#0f8c86',legs:'#3b4fa8',shoe:'#e8432e',wear:'hoodie',cut:'tuft'},
  mom:{hair:'#8a3b1e',top:'#e8558a',top2:'#c23a6e',legs:'#4a3a78',shoe:'#5b3b8c',wear:'dress',cut:'long',lash:1},
  dad:{hair:'#3a2a22',top:'#4f7fd6',top2:'#365fb0',legs:'#6b5136',shoe:'#4a3428',wear:'shirt',cut:'side',lip:1},
  grandma:{hair:'#d9d6e6',top:'#9a6fd0',top2:'#7a50b4',legs:'#7a5a8c',shoe:'#b52a18',wear:'cardigan',cut:'bun',specs:1,lash:1},
  kid:{hair:'#c9772a',top:'#ffb52e',top2:'#e08f10',legs:'#2f7d5b',shoe:'#4aa3ff',wear:'tee',cut:'cap',dots:1},
  friend:{hair:'#2b2330',skin:'#a86d48',top:'#ff7a3c',top2:'#d95a20',legs:'#33406e',shoe:'#ffd83b',wear:'jacket',cut:'curly'},
  boss:{hair:'#5b5b66',top:'#3b3f55',top2:'#2a2d40',legs:'#2a2d40',shoe:'#1c1c28',wear:'suit',cut:'side',specs:1},
  farmer:{hair:'#7a4a26',top:'#d9534a',top2:'#b03a34',legs:'#3f66b0',shoe:'#5a3b22',wear:'shirt',cut:'straw'},
  worker:{hair:'#3a2a22',skin:'#c98a5c',top:'#ff8a1f',top2:'#d96a08',legs:'#3b4a63',shoe:'#4a3428',wear:'jacket',cut:'helmet'},
  scientist:{hair:'#2b2330',top:'#f4f6fb',top2:'#c9d2e2',legs:'#4a5a78',shoe:'#2b2840',wear:'shirt',cut:'bun',specs:1,lash:1},
  cook:{hair:'#5a2d1e',top:'#fdfdfd',top2:'#d5dbe8',legs:'#5b6478',shoe:'#2b2840',wear:'shirt',cut:'chef',lip:1},
  king:{hair:'#8a5a2a',top:'#8d3fb5',top2:'#6b2a8f',legs:'#c23a3a',shoe:'#5a2d1e',wear:'suit',cut:'crown',lip:1}};
const line=(w,f,col=PEN)=>{c.beginPath();f();c.lineWidth=w;c.strokeStyle=col;c.lineCap=c.lineJoin='round';c.stroke()};
const HAIRCUT={ // [behind the head, in front of it]
  long:[q=>P(q,9,()=>{c.moveTo(-60,-160);c.bezierCurveTo(-230,-150,-190,60,-196,190);c.quadraticCurveTo(-150,226,-96,190);c.lineTo(96,190);c.quadraticCurveTo(150,226,196,190);c.bezierCurveTo(190,60,230,-150,60,-160);c.closePath()}),0],
  bun:[q=>{el(0,-206,66,56,q,9);line(5,()=>{c.arc(0,-206,34,.4,3.4)})},0],
  curly:[q=>{for(let i=0;i<9;i++){const a=Math.PI*(.96+i*.135);el(Math.cos(a)*138,-30+Math.sin(a)*140,56,52,q,9)}el(0,-60,150,120,q,0)},0],
  cap:[0,()=>{P('#e8432e',9,()=>{c.moveTo(-150,-86);c.quadraticCurveTo(-136,-226,0,-222);c.quadraticCurveTo(136,-226,150,-86);c.closePath()});line(5,()=>{c.moveTo(0,-220);c.lineTo(0,-104);c.moveTo(-70,-206);c.quadraticCurveTo(-96,-150,-88,-100);c.moveTo(70,-206);c.quadraticCurveTo(96,-150,88,-100)},'#b52a18');el(0,-222,14,10,'#b52a18',6);rr(-6,-112,206,34,16,'#b52a18')}],
  straw:[0,()=>{P('#f0c75e',9,()=>{c.moveTo(-104,-104);c.quadraticCurveTo(-96,-232,0,-232);c.quadraticCurveTo(96,-232,104,-104);c.closePath()});rr(-104,-140,208,30,6,'#b5482e',6);el(0,-100,232,34,'#f0c75e',9);line(4,()=>{c.moveTo(-190,-98);c.quadraticCurveTo(0,-74,190,-98)},'#c99a34')}],
  helmet:[0,()=>{P('#ffd83b',9,()=>{c.moveTo(-152,-90);c.quadraticCurveTo(-146,-238,0,-238);c.quadraticCurveTo(146,-238,152,-90);c.closePath()});rr(-24,-248,48,150,20,'#ffe98a',7);rr(-184,-108,368,32,16,'#f0b81c',9)}],
  chef:[0,()=>{for(const e of[-1,1])el(e*76,-236,74,64,'#fff',9);el(0,-262,88,76,'#fff',9);rr(-112,-206,224,112,14,'#fff',9);rr(-104,-198,208,40,8,'#fff',0);line(5,()=>{for(const x of[-50,0,50]){c.moveTo(x,-170);c.lineTo(x,-120)}},'#c9d2e2')}],
  crown:[0,()=>{poly([[-128,-96],[-146,-240],[-72,-172],[0,-270],[72,-172],[146,-240],[128,-96]],'#ffd83b',10);for(const x of[-76,0,76])el(x,-124,14,14,x?'#4aa3ff':'#e8432e',6)}]};
// face: {eyes:'open|wide|shut|half|sq|joy', look:[x,y], mouth:'o|scream|flat|smile|grit|wob|puff|laugh', brow:-1..1, sweat, t}
function head(x,y,s,f={},q=LOOKS.you){G(x,y,s,f.tilt||0,()=>{const t=f.t||0,L=f.look||[0,0],sk=f.skin||q.skin||SKIN,hair=q.hair,cut=HAIRCUT[q.cut]||[],dark=q.skin?'#8a5436':'#f0a37c';
  const sq=f.squash||0;c.scale(1+sq*.12,1-sq*.12);if(cut[0])cut[0](hair);
  P(hair,9,()=>{c.ellipse(0,-34,152,140,0,Math.PI*.93,Math.PI*2.07)});
  for(const d of[-1,1]){el(d*140,18,26,34,sk);line(5,()=>c.arc(d*140,18,12,d>0?-1.2:Math.PI-1.2,d>0?1.2:Math.PI+1.2),dark)}
  P(sk,9,()=>{c.moveTo(-136,-20);c.bezierCurveTo(-140,-150,140,-150,136,-20);c.bezierCurveTo(140,110,72,152,0,152);c.bezierCurveTo(-72,152,-140,110,-136,-20)});
  c.save();c.globalAlpha=f.red?0:.4;for(const d of[-1,1])el(d*94,66,26,17,q.skin?'#d9704a':'#ff8f7a',0);c.restore();
  if(q.dots)for(const d of[-1,1])for(let i=0;i<3;i++)el(d*(80+i*15),58+(i%2)*12,3.5,3.5,'#c9772a',0);
  if(f.puff){el(-92,84,46*f.puff,42*f.puff,sk,7);el(92,84,46*f.puff,42*f.puff,sk,7);c.fillStyle=sk;c.fillRect(-90,44,180,80)}
  if(f.red){c.save();c.globalAlpha=f.red*.75;el(0,30,118,108,'#ff3b30',0);c.restore()}
  P(hair,9,()=>{c.moveTo(-146,-26);c.quadraticCurveTo(-158,-190,0,-184);c.quadraticCurveTo(158,-190,146,-26);if(q.cut=='side'){c.quadraticCurveTo(130,-96,60,-104);c.quadraticCurveTo(-40,-70,-96,-96);c.quadraticCurveTo(-126,-76,-146,-26)}
    else{c.quadraticCurveTo(118,-86,70,-92);c.quadraticCurveTo(52,-60,22,-98);c.quadraticCurveTo(-10,-54,-42,-100);c.quadraticCurveTo(-70,-58,-92,-88);c.quadraticCurveTo(-126,-76,-146,-26)}});
  c.save();c.globalAlpha=.3;line(11,()=>{c.moveTo(-104,-120);c.quadraticCurveTo(-70,-158,-14,-160);c.moveTo(18,-160);c.lineTo(30,-158)},'#ffffff');c.restore();
  if(q.cut=='tuft')P(hair,9,()=>{const w=8*wob(t,1.3)+(f.fly||0)*30;c.moveTo(-26,-180);c.quadraticCurveTo(-46,-240+w,-4,-236-w*.4);c.quadraticCurveTo(10,-218,22,-182)});
  const e=f.eyes||'open',ey=6,r=e=='wide'?49:41,bl=(e=='open'||e=='wide')&&((t+.6)%2.9<.12);
  for(const d of [-1,1]){const ex=d*57;
    if(e=='joy')line(13,()=>{c.moveTo(ex-34,ey+16);c.quadraticCurveTo(ex,ey-34,ex+34,ey+16)});
    else if(e=='shut'||bl)line(11,()=>{c.moveTo(ex-32,ey+4);c.quadraticCurveTo(ex,ey+26,ex+32,ey+4)});
    else if(e=='sq')line(12,()=>{c.moveTo(ex-d*26,ey-22);c.lineTo(ex+d*22,ey+3);c.lineTo(ex-d*26,ey+28)});
    else{el(ex,ey,r*.92,r*1.08,'#fff',8);
      const pr=e=='wide'?15:21;el(ex+L[0]*18,ey+L[1]*20,pr,pr,INK,0);el(ex+L[0]*18-6,ey+L[1]*20-7,6,6,'#fff',0);el(ex+L[0]*18+6,ey+L[1]*20+7,3,3,'#fff',0);
      if(e=='half'){c.save();c.beginPath();c.ellipse(ex,ey,r*.92+1,r*1.08+1,0,0,TAU);c.clip();c.fillStyle=sk;c.fillRect(ex-60,ey-60,120,54+(f.lid||0)*60);c.restore();line(9,()=>{c.moveTo(ex-36,ey-6+(f.lid||0)*60);c.lineTo(ex+36,ey-6+(f.lid||0)*60)})}
      if(q.lash)line(8,()=>{c.moveTo(ex+d*30,ey-26);c.lineTo(ex+d*50,ey-40);c.moveTo(ex+d*37,ey-10);c.lineTo(ex+d*56,ey-18)})}
    if(f.brow!=null)line(16,()=>{const b=f.brow,up=e=='wide'||e=='joy'?12:0;c.moveTo(ex-d*32,ey-62+b*22-up);c.lineTo(ex+d*34,ey-62-b*20-up)},q.cut=='bun'?'#8f8aa8':INK)}
  if(q.specs)for(const d of[-1,1]){el(d*57,6,52,50,null,9);if(d<0)line(9,()=>{c.moveTo(-8,2);c.lineTo(8,2)})}
  line(8,()=>{c.moveTo(-6,40);c.quadraticCurveTo(12,52,-4,58)});
  // The mouth is a little bigger than life: it has to be read on a phone.
  const m=f.mouth||'flat',my=96;G(0,my,1.2,0,()=>{
    if(m=='o')el(0,2,20+3*wob(t,3),26,'#6b1226',8);
    if(m=='scream'||m=='laugh'){const o=1+.06*wob(t,9),g=m=='laugh';P('#6b1226',9,()=>{if(g){c.moveTo(-60,-30);c.quadraticCurveTo(0,-18,60,-30);c.quadraticCurveTo(56,44*o,0,46*o);c.quadraticCurveTo(-56,44*o,-60,-30);c.closePath()}else c.roundRect(-50*o,-32,100*o,70*o,34)});el(0,26,28,13,'#ff6b81',0);rr(g?-40:-33,g?-22:-28,g?80:66,13,5,'#fff',0)}
    if(m=='flat')line(10,()=>{c.moveTo(-28,0);c.lineTo(28,0)});
    if(m=='smile'){P('#6b1226',9,()=>{c.moveTo(-48,-18);c.quadraticCurveTo(0,58,48,-18);c.closePath()});rr(-30,-15,60,11,4,'#fff',0);el(0,14,17,6,'#ff6b81',0)}
    if(m=='smirk')line(10,()=>{c.moveTo(-34,2);c.quadraticCurveTo(10,18,42,-14);c.moveTo(38,-22);c.lineTo(48,-8)});
    if(m=='grit'){rr(-48,-18,96,36,14,'#fff',9);line(5,()=>{for(let i=-2;i<3;i++){c.moveTo(i*18,-16);c.lineTo(i*18,16)}c.moveTo(-46,0);c.lineTo(46,0)})}
    if(m=='wob')line(10,()=>{c.moveTo(-44,4);for(let i=0;i<=8;i++)c.lineTo(-44+i*11,(i%2?9:-7)+3*wob(t,5,i))})});
  if(q.lip)P(hair,8,()=>{c.moveTo(0,62);c.quadraticCurveTo(44,42,72,80);c.quadraticCurveTo(30,84,0,74);c.quadraticCurveTo(-30,84,-72,80);c.quadraticCurveTo(-44,42,0,62)});
  if(f.sweat)for(let i=0;i<3;i++){const k=(t*.9+i/3)%1;G([-120,124,96][i],-60+k*120,1-k*.3,0,()=>P('#7fd8ff',5,()=>{c.moveTo(0,-20);c.quadraticCurveTo(18,8,0,14);c.quadraticCurveTo(-18,8,0,-20)}))}
  if(cut[1])cut[1](hair)})}
const finger=(x1,y1,x2,y2,w,col)=>{for(const[l,q]of[[w+10,PEN],[w,col]])line(l,()=>{c.moveTo(x1,y1);c.lineTo(x2,y2)},q)};
// A hand at the end of an arm that points along r: rest, open, fist, point or grip. d = which side the thumb is on.
function hand(x,y,r,kind='rest',d=1,col=SKIN){G(x,y,1,r,()=>{const w=18;
  if(kind=='open')for(const a of[-.62,-.2,.2,.62])finger(10,a*26,Math.cos(a)*62,Math.sin(a)*70,w,col);
  if(kind=='point')finger(10,-d*8,74,-d*8,w+4,col);
  if(kind=='open'||kind=='rest')finger(0,-d*16,kind=='open'?20:26,-d*(kind=='open'?52:36),w,col);
  el(4,0,kind=='rest'?35:33,kind=='rest'?30:33,col,8);
  if(kind=='open'){c.fillStyle=col;c.fillRect(8,-20,26,40)}
  if(kind=='fist'||kind=='grip'||kind=='point'){line(6,()=>{for(const q of kind=='point'?[8,20]:[-10,4,18]){c.moveTo(18,q*d);c.lineTo(34,q*d)}});finger(-2,-d*14,14,-d*(kind=='grip'?26:8),12,col)}})}
const TORSO=b=>{c.moveTo(-104,-490+b);c.quadraticCurveTo(0,-540+b,104,-490+b);c.quadraticCurveTo(130,-330,114,-226);c.quadraticCurveTo(0,-196,-114,-226);c.quadraticCurveTo(-130,-330,-104,-490+b)};
const CLOTHES={
  hoodie(q,b){P(q.top2,8,()=>{c.moveTo(-62,-232);c.lineTo(-46,-318);c.lineTo(46,-318);c.lineTo(62,-232);c.closePath()});P(q.top2,8,()=>{c.moveTo(-84,-498+b);c.quadraticCurveTo(0,-430+b,84,-498+b);c.quadraticCurveTo(0,-540+b,-84,-498+b)});line(7,()=>{c.moveTo(-24,-470+b);c.lineTo(-27,-400+b);c.moveTo(24,-470+b);c.lineTo(22,-388+b)},'#ffffff');line(6,()=>{c.moveTo(-106,-250);c.quadraticCurveTo(0,-222,106,-250)},q.top2)},
  dress(q,b){P(q.top,9,()=>{c.moveTo(-100,-300);c.quadraticCurveTo(-150,-190,-164,-120);c.quadraticCurveTo(0,-76,164,-120);c.quadraticCurveTo(150,-190,100,-300);c.closePath()});for(const[x,y]of[[-70,-180],[0,-150],[74,-184],[-30,-230],[44,-236]])el(x,y,9,9,'#ffd0e0',0);rr(-112,-318,224,30,12,q.top2,8);line(9,()=>{c.moveTo(-52,-506+b);c.quadraticCurveTo(0,-440+b,52,-506+b)},'#ffffff');el(0,-464+b,9,9,'#ffd83b',5)},
  shirt(q,b){for(const e of[-1,1])poly([[0,-490+b],[e*66,-514+b],[e*46,-452+b]],q.top2,7);line(6,()=>{c.moveTo(0,-486+b);c.lineTo(0,-226)});for(let i=0;i<3;i++)el(12,-430+i*62,5,5,'#fff',0);rr(34,-440+b,48,50,8,q.top2,6);rr(-114,-248,228,32,8,'#4a3428',8);rr(-18,-250,36,36,6,'#ffd83b',6)},
  cardigan(q,b){P('#f4e6ff',8,()=>{c.moveTo(-50,-506+b);c.lineTo(0,-330);c.lineTo(50,-506+b);c.closePath()});P(q.top2,9,()=>{c.moveTo(-112,-250);c.quadraticCurveTo(-132,-150,-124,-104);c.quadraticCurveTo(0,-74,124,-104);c.quadraticCurveTo(132,-150,112,-250);c.closePath()});line(7,()=>{c.moveTo(0,-330);c.lineTo(0,-226)});for(let i=0;i<3;i++)el(0,-310+i*34,8,8,'#ffd83b',5);for(let i=-2;i<3;i++)el(i*18,-486+b+18-Math.abs(i)*7,8,8,'#fff',4)},
  tee(q,b){for(let i=0;i<3;i++)line(17,()=>{const z=116-i*2;c.moveTo(-z,-400+i*56);c.quadraticCurveTo(0,-376+i*56,z,-400+i*56)},'#fff3d0');line(9,()=>{c.moveTo(-50,-508+b);c.quadraticCurveTo(0,-470+b,50,-508+b)},q.top2)},
  jacket(q,b){P('#fff',8,()=>{c.moveTo(-44,-508+b);c.lineTo(-34,-222);c.lineTo(34,-222);c.lineTo(44,-508+b);c.closePath()});for(const e of[-1,1]){poly([[e*36,-510+b],[e*84,-498+b],[e*56,-400+b]],q.top2,7);line(6,()=>{c.moveTo(e*62,-300);c.lineTo(e*96,-312)})}star(0,-360,20,'#ffd83b')},
  suit(q,b){P('#fff',8,()=>{c.moveTo(-50,-510+b);c.lineTo(0,-330);c.lineTo(50,-510+b);c.closePath()});poly([[-13,-486+b],[13,-486+b],[20,-380],[0,-350],[-20,-380]],'#e8432e',7);for(const e of[-1,1])poly([[e*50,-512+b],[e*88,-490+b],[e*6,-322]],q.top2,7);el(0,-290,7,7,'#aab4c8',4);el(0,-256,7,7,'#aab4c8',4);poly([[52,-420+b],[84,-420+b],[76,-446+b],[60,-440+b]],'#fff',5)}};
// A body standing with its feet at (x,y). arms: left and right as [hand x, hand y, bend, kind of hand or a drawing that it holds];
// feet: the same as [x,y,turn]; sit: the knees come forward; under: arms that go behind the body; squash > 0 = pressed flat, < 0 = stretched
function guy(x,y,s,o={},q=LOOKS.you){const v=o.squash||0;G(x,y,[s*(1+v*.16),s*(1-v*.16)],o.lean||0,()=>{const t=o.t||0,b=5*wob(t,.6)+(o.sink||0),sk=q.skin||SKIN,skirt=q.wear=='dress'||q.wear=='cardigan',hip=-250+(o.sink||0);
  const w=o.walk||0,u=t*2.2*(w>1?1.25:1);
  for(const i of[0,1]){const d=i?1:-1,g=Math.sin(u*TAU+i*Math.PI),h=Math.cos(u*TAU+i*Math.PI),[fx,fy,fr]=o.sit?[d*84,-16,0]:o.feet?o.feet[i]:w?[d*22+g*96*Math.min(1.3,w),-16-Math.max(0,h)*62*w,Math.max(0,h)*.35]:[d*54,-16,0];
    if(o.sit){limb(d*76,hip+44,fx,fy-8,0,50,skirt?sk:q.legs);limb(d*40,hip+6,d*76,hip+40,0,66,skirt?q.top2:q.legs)}
    else limb(d*42,hip,fx,fy-8,o.feet?d*-.18:w?-.16*Math.max(0,h):d*.05,skirt?40:56,skirt?sk:q.legs);if(skirt)limb(fx-(fx-d*42)*.16,fy-46,fx,fy-10,0,40,'#ffffff');
    G(fx,fy,1,fr||0,()=>{const e=w?1:d;P(q.shoe,8,()=>{c.moveTo(-30*e,-30);c.quadraticCurveTo(-46*e,10,-34*e,14);c.lineTo(56*e,14);c.quadraticCurveTo(60*e,-18,18*e,-24);c.lineTo(8*e,-38);c.closePath()});rr(e>0?-38:-58,8,96,15,7,'#fff',7);line(5,()=>{c.moveTo(8*e,-20);c.lineTo(22*e,-10)},'#fff')})}
  const A=o.arms||[[-150,-250,.2],[150,-250,-.2]],sleeve=q.wear=='tee'?sk:q.top;
  const arm=i=>{const d=i?1:-1,[ax,ay_,z,k]=A[i],ay=ay_+b,X=d*92,Y=-450+b,mx=(X+ax)/2+(ay-Y)*z,my=(Y+ay)/2-(ax-X)*z,r=Math.atan2(ay-my,ax-mx);limb(X,Y,ax,ay,z,48,sleeve);
    if(q.wear=='tee')limb(X,Y,mix(X,mx,.55),mix(Y,my,.55),0,54,q.top);else G(ax-Math.cos(r)*30,ay-Math.sin(r)*30,1,r,()=>rr(-10,-31,20,62,8,q.wear=='suit'||q.wear=='shirt'?'#ffffff':q.top2,7));
    if(typeof k=='function'){k(ax,ay,r);hand(ax,ay,r,'grip',d,sk)}else hand(ax,ay,r,k||'rest',-d,sk)};
  for(const i of o.under||[])arm(i);
  P(q.top,9,()=>TORSO(b));c.save();c.beginPath();TORSO(b);c.clip();c.globalAlpha=.16;c.fillStyle=INK;c.beginPath();c.ellipse(130,-330,70,210,.1,0,TAU);c.fill();c.restore();
  if(CLOTHES[q.wear])CLOTHES[q.wear](q,b);
  head((o.hx||0),-640+b*1.4+(o.hy||0),1,{t,...o.face},q);
  for(const i of[0,1])if(!(o.under||[]).includes(i))arm(i)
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
