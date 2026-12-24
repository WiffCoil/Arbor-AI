// The director. It turns the choices for a line (see cartoon.py) into an acted-out picture:
// {place, night, who, does, feels, thing, thing_does, size, alive, camera, when, shout, speaker}
const FEEL={
  happy:{eyes:'open',mouth:'smile',brow:-.2},scared:{eyes:'wide',mouth:'scream',brow:-1,sweat:1},angry:{eyes:'open',mouth:'grit',brow:1.2,red:.5},
  sad:{eyes:'half',lid:.1,mouth:'wob',brow:-1,cry:1},surprised:{eyes:'wide',mouth:'o',brow:-.5},tired:{eyes:'half',lid:.45,mouth:'flat',brow:-.4},
  disgusted:{eyes:'half',lid:.2,mouth:'wob',brow:.7,skin:'#c3d99a'},proud:{eyes:'half',lid:.15,mouth:'smirk',brow:.3},
  embarrassed:{eyes:'open',mouth:'wob',brow:-.8,red:.9,look:[-.9,.4]},calm:{eyes:'open',mouth:'smirk'}};
const CAST={you:[guy,head]};
const glasses=()=>{for(const d of[-1,1])el(d*56,6,50,46,null,9);P(null,9,()=>{c.moveTo(-8,2);c.lineTo(8,2)})};
CAST.mom=person({hair:'#8a3b1e',top:'#e8558a',top2:'#c23a6e',legs:'#4a3a78',hat:()=>{for(const d of[-1,1])P('#8a3b1e',9,()=>{c.moveTo(d*112,-90);c.quadraticCurveTo(d*200,10,d*158,150);c.quadraticCurveTo(d*120,130,d*128,20);c.closePath()});el(118,58,13,13,'#ffd83b',6);el(-118,58,13,13,'#ffd83b',6)}});
CAST.dad=person({hair:'#3a2a22',top:'#4f7fd6',top2:'#365fb0',legs:'#6b5136',hat:()=>P('#3a2a22',8,()=>{c.moveTo(0,64);c.quadraticCurveTo(44,44,70,84);c.quadraticCurveTo(30,86,0,78);c.quadraticCurveTo(-30,86,-70,84);c.quadraticCurveTo(-44,44,0,64)})});
CAST.grandma=person({hair:'#d9d6e6',top:'#9a6fd0',top2:'#7a50b4',legs:'#7a5a8c',hat:()=>{el(0,-214,62,52,'#d9d6e6',9);glasses()}});
CAST.kid=person({hair:'#c9772a',top:'#ffb52e',top2:'#e08f10',legs:'#2f7d5b',hat:()=>{P('#e8432e',9,()=>{c.moveTo(-150,-92);c.quadraticCurveTo(-130,-226,0,-222);c.quadraticCurveTo(130,-226,150,-92);c.closePath()});rr(20,-112,190,34,16,'#b52a18')}});
CAST.friend=person({hair:'#2b2330',skin:'#a86d48',top:'#ff7a3c',top2:'#d95a20',legs:'#33406e'});
CAST.boss=person({hair:'#5b5b66',top:'#3b3f55',top2:'#2a2d40',legs:'#2a2d40',hat:glasses});
const people=(who,x,y,s,o)=>{const k=who=='kid'?.74:1;(CAST[who]||CAST.you)[0](x,y,s*k,o)};

// ---- things: shapes on a sheet, drawn by whoever filled the sketchbook ----
// The outline of each kind of shape, in a box from (-X,-Y) to (X,Y).
const OUTLINE={
  oval(X,Y,q){if(q.surface!='furry')return c.ellipse(0,0,X,Y,0,0,TAU);const n=Math.max(16,Math.round((X+Y)/9)),k=1+9/Math.max(40,Math.min(X,Y)); // fur: little tufts all around
    for(let i=0;i<=n;i++){const a=i/n*TAU,b=(i+.62)/n*TAU;c.lineTo(Math.cos(a)*X*.985,Math.sin(a)*Y*.985);if(i<n)c.lineTo(Math.cos(b)*X*k,Math.sin(b)*Y*k)}c.closePath()},
  box(X,Y){c.roundRect(-X,-Y,2*X,2*Y,Math.min(X,Y)*.32)},
  triangle(X,Y){c.moveTo(0,-Y);c.lineTo(X,Y);c.lineTo(-X,Y);c.closePath()},
  dome(X,Y){c.moveTo(-X,Y);c.bezierCurveTo(-X,-Y*1.7,X,-Y*1.7,X,Y);c.closePath()},
  bowl(X,Y){c.moveTo(-X,-Y);c.bezierCurveTo(-X,Y*1.7,X,Y*1.7,X,-Y);c.closePath()},
  drop(X,Y){c.moveTo(0,-Y);c.bezierCurveTo(X*.4,-Y*.2,X,0,X,Y*.4);c.bezierCurveTo(X,Y*1.2,-X,Y*1.2,-X,Y*.4);c.bezierCurveTo(-X,0,-X*.4,-Y*.2,0,-Y);c.closePath()},
  star(X,Y){for(let i=0;i<10;i++){const r=i%2?.46:1,a=i/10*TAU-TAU/4;c.lineTo(Math.cos(a)*r*X,Math.sin(a)*r*Y)}c.closePath()},
  heart(X,Y){c.moveTo(0,Y);c.bezierCurveTo(-X*1.7,-Y*.1,-X*.8,-Y*1.5,0,-Y*.45);c.bezierCurveTo(X*.8,-Y*1.5,X*1.7,-Y*.1,0,Y);c.closePath()}};
// What a part is made of. Drawn inside its outline, with v = a darker and l = a lighter tone of its own color.
const TONE=(hex,k)=>{const n=parseInt(hex.slice(1),16),t=k<0?[43,28,80]:[255,255,240],m=Math.abs(k);return`rgb(${[n>>16,n>>8&255,n&255].map((v,i)=>Math.round(v+(t[i]-v)*m))})`};
const ink=(v,f)=>{c.beginPath();f();c.lineWidth=4;c.strokeStyle=v;c.lineCap='round';c.stroke()};
const SURFACE={
  furry(X,Y,v){ink(v,()=>{for(let y=-Y*.72,r=0;y<Y;y+=30,r++)for(let x=-X+(r%2?13:28);x<X;x+=34){const z=rnd(r*31+Math.round(x+X));c.moveTo(x+z*8,y);c.lineTo(x+z*8+3,y+9+z*5);c.lineTo(x+z*8+9,y+1)}})},
  feathered(X,Y,v){ink(v,()=>{for(let y=-Y*.6,r=0;y<Y;y+=24,r++)for(let x=-X+(r%2?0:17);x<X;x+=34){c.moveTo(x-13,y);c.quadraticCurveTo(x,y+22,x+13,y)}})},
  scaly(X,Y,v){ink(v,()=>{for(let y=-Y,r=0;y<Y+20;y+=20,r++)for(let x=-X+(r%2?0:15);x<X+20;x+=30){c.moveTo(x-15,y);c.arc(x,y,15,Math.PI,0,true)}})},
  spotted(X,Y,v){const n=Math.max(4,Math.min(14,X*Y/1500));for(let i=0;i<n;i++){const a=i*2.4,r=Math.sqrt((i+.5)/n)*.86,z=(.7+.6*rnd(i+4))*Math.min(17,4+Math.min(X,Y)*.17);el(Math.cos(a)*r*X,Math.sin(a)*r*Y,z*1.15,z,v,0)}},
  striped(X,Y,v){const n=X>=Y;for(let i=-3;i<=3;i++){const k=i*Math.max(X,Y)*.3,z=Math.max(X,Y)*.06;n?poly([[k-z,-Y*1.2],[k+z,-Y*1.2],[k+z*1.5,Y*1.2],[k-z*.2,Y*1.2]],v,0):poly([[-X*1.2,k-z],[X*1.2,k-z*1.4],[X*1.2,k+z*.4],[-X*1.2,k+z]],v,0)}},
  wooden(X,Y,v){const n=X>=Y,A=n?X:Y,B=n?Y:X;ink(v,()=>{for(let b=-B+16,i=0;b<B;b+=24,i++){const m=k=>n?c.moveTo(-A,k):c.moveTo(k,-A),z=8*(rnd(i+3)-.5);m(b);n?c.bezierCurveTo(-A*.3,b+z+7,A*.3,b+z-7,A,b):c.bezierCurveTo(b+z+7,-A*.3,b+z-7,A*.3,b,A)}});ink(v,()=>c.ellipse(n?A*.35:0,n?0:A*.3,11,8,0,0,TAU))},
  checked(X,Y,v){c.save();c.globalAlpha=.55;for(let x=-X;x<X;x+=44){c.fillStyle=v;c.fillRect(x+8,-Y*1.2,20,Y*2.4)}for(let y=-Y;y<Y;y+=44)c.fillRect(-X*1.2,y+8,X*2.4,20);c.restore()},
  shiny(X,Y,v,l){c.save();c.globalAlpha=.75;poly([[-X*.62,-Y],[-X*.3,-Y],[-X*.72,Y],[-X*1.04,Y]],'#fff',0);poly([[-X*.18,-Y],[-X*.06,-Y],[-X*.48,Y],[-X*.6,Y]],'#fff',0);c.restore()}};
function shape(q){const{x,y,w,h}=q,L=Math.min(9,2+Math.min(w,h)/6);G(x,y,1,(q.tilt||0)*Math.PI/180,()=>{const X=w/2,Y=h/2,path=()=>{c.beginPath();(OUTLINE[q.kind]||OUTLINE.oval)(X,Y,q)},a=-(q.tilt||0)*Math.PI/180;
  path();c.fillStyle=q.color;c.fill();
  if(Math.min(w,h)>26){c.save();path();c.clip(); // The light comes from the top left, however the part is turned.
    const v=TONE(q.color,-.17),dx=Math.cos(a)*.17-Math.sin(a)*.2,dy=Math.sin(a)*.17+Math.cos(a)*.2;
    c.fillStyle=v;c.fillRect(-X*1.3,-Y*1.3,w*1.3,h*1.3);c.save();c.translate(-dx*Math.min(X,Y),-dy*Math.min(X,Y));c.beginPath();(OUTLINE[q.kind]||OUTLINE.oval)(X*1.02,Y*1.02,{});c.fillStyle=q.color;c.fill();c.restore();
    if(SURFACE[q.surface])SURFACE[q.surface](X,Y,TONE(q.color,q.color=='#2b2840'?.22:-.24),TONE(q.color,.5));
    c.restore()}
  path();c.lineWidth=L;c.strokeStyle=INK;c.lineJoin='round';c.stroke()})}
function bounds(d){let a=1e9,b=1e9,e=-1e9,f=-1e9;for(const q of d){const r=(q.tilt||0)*Math.PI/180,w=(Math.abs(q.w*Math.cos(r))+Math.abs(q.h*Math.sin(r)))/2,h=(Math.abs(q.w*Math.sin(r))+Math.abs(q.h*Math.cos(r)))/2;
  a=Math.min(a,q.x-w);e=Math.max(e,q.x+w);b=Math.min(b,q.y-h);f=Math.max(f,q.y+h)}return{x:(a+e)/2,top:b,foot:f,w:e-a,h:f-b}}
const facing=d=>d.find(q=>/^(head|face)$/i.test(q.part||''))||[...d].sort((p,q)=>q.w*q.h-p.w*p.h)[0];
// (x,y) = the middle of its foot; at s = 1 its longest side is 400
let NOW={};
function thing(d,x,y,s,o={}){if(!d||!d.length)return;const b=bounds(d),k=400/Math.max(b.w,b.h),T=o.T||0,q=o.squash||0;
  G(x,y,s,o.r||0,()=>{c.scale(1+q*.22,(1-q*.22)*(o.flat??1));c.scale(k,k);c.translate(-b.x,-b.foot);d.forEach(shape);
    if(o.alive){const f=facing(d),m=FEEL[o.feels]||FEEL.calm,z=Math.min(f.w,f.h)/210;G(f.x,f.y-f.h*.04,z,0,()=>{const L=o.look||[.3*wob(T,.3),0],wide=m.eyes=='wide',blink=(T+.9)%2.7<.12;
      for(const e of[-1,1]){if(blink)P(null,9,()=>{c.moveTo(e*40-24,0);c.quadraticCurveTo(e*40,14,e*40+24,0)});else{el(e*40,0,wide?36:30,wide?42:34,'#fff',8);el(e*40+L[0]*12,L[1]*12+2,wide?11:15,wide?11:15,INK,0);el(e*40+L[0]*12-4,L[1]*12-4,4,4,'#fff',0)}
        if(m.brow!=null)P(null,11,()=>{c.moveTo(e*16,-52+m.brow*16);c.lineTo(e*66,-52-m.brow*16)})}
      const talk=o.talk?14+16*Math.abs(wob(T,3.3)):0;
      if(o.gulp>.02){el(0,74,26+58*o.gulp,8+70*o.gulp,'#6b1226',9);el(0,74+44*o.gulp,(26+58*o.gulp)*.6,22*o.gulp,'#ff7d8f',0)}else if(talk)el(0,62,26,talk,'#6b1226',8);else if(m.mouth=='scream'||m.mouth=='o')el(0,62,22,26+3*wob(T,6),'#6b1226',8);
      else if(m.mouth=='smile'||m.mouth=='smirk')P(null,9,()=>c.arc(0,40,30,.25,2.9));else if(m.mouth=='grit'){rr(-34,48,68,28,10,'#fff',8);P(null,4,()=>{for(const i of[-14,0,14]){c.moveTo(i,50);c.lineTo(i,74)}})}
      else P(null,9,()=>{c.moveTo(-26,66);c.quadraticCurveTo(-8,50,8,62);c.quadraticCurveTo(18,70,28,60)});for(const w of NOW.wears||[])WEARS[w]?.(T);const top=(b.foot-b.h-f.y+f.h*.04)/z;for(const w of NOW.wears||[])ONTOP[w]&&G(0,top,Math.min(1.5,b.w/z/230),.05*wob(T,1),()=>ONTOP[w](T))})}})}
// What a thing puts on it keeps on: round the face, or on top of its head.
const WEARS={mustache(T){for(const e of[-1,1])G(0,34,1,e*.05*wob(T,1.6),()=>P('#4a2f28',8,()=>{c.moveTo(0,-8);c.quadraticCurveTo(e*30,-26,e*62,4);c.quadraticCurveTo(e*84,14,e*92,-14);c.quadraticCurveTo(e*92,42,e*48,34);c.quadraticCurveTo(e*16,30,0,12);c.closePath()}))},
  glasses(){for(const e of[-1,1])rr(e*42-38,-32,76,62,20,'#2b2840',8);rr(-10,-12,20,10,4,INK);for(const e of[-1,1])P('rgba(255,255,255,.55)',0,()=>{c.moveTo(e*42-22,10);c.lineTo(e*42-2,-22);c.lineTo(e*42+10,-22);c.lineTo(e*42-10,10)})},
  tie(){for(const e of[-1,1])poly([[0,112],[e*52,88],[e*52,136]],'#e8432e',8);el(0,112,14,16,'#b52a18',7)},
  scarf(T){rr(-110,92,220,40,20,'#e8432e',9);rr(40,110,40,100,12,'#e8432e',9)}};
const ONTOP={hat(){rr(-95,-22,190,28,14,'#2b2840',9);rr(-58,-130,116,116,12,'#2b2840',9);rr(-58,-52,116,26,4,'#e8432e',0)},crown(){poly([[-80,0],[-90,-100],[-42,-52],[0,-120],[42,-52],[90,-100],[80,0]],'#ffd83b',10);el(0,-30,12,12,'#e8432e',6)}};

// ---- places: T = film seconds, d = night, k = the knock that everything in the place feels ----
const wall=(a,b,y=1380)=>{c.fillStyle=a;c.fillRect(-1500,-1500,4200,3000);c.fillStyle=b;c.fillRect(-1500,y,4200,1600);P(null,9,()=>{c.moveTo(-1500,y);c.lineTo(2700,y)})};
const sky=(T,d,k)=>{c.fillStyle=d?grad(0,-300,0,1380,'#14143c','#3b2f78'):grad(0,-300,0,1380,'#4db4ff','#c9f0ff');c.fillRect(-1500,-1500,4200,3400);
  if(d){for(let i=0;i<40;i++)el(-500+rnd(i)*2100,-400+rnd(i+70)*1200,3+2.5*Math.abs(wob(T,.5,i)),3+2.5*Math.abs(wob(T,.5,i)),'#fff',0);el(840,200,90,90,'#fff3c4');el(810,180,16,16,'#e6d79a',0);el(870,226,22,22,'#e6d79a',0)}
  else{G(860,190,1,T*.2,()=>{for(let i=0;i<10;i++)G(0,0,1,i/10*TAU,()=>poly([[-18,-120],[18,-120],[0,-185-14*wob(T,1,i)]],'#ffc21c',7));el(0,0,96,96,'#ffd83b')});for(let i=0;i<3;i++)cloud((i*560+T*34)%2000-460,170+i*130,1.1-.2*i)}};
const PLACES={
  bedroom(T,d,k){room(T,{day:!d});lamp(940,1090-24*k,d)},
  kitchen(T,d,k){kitchen(T,{dark:d});for(let i=0;i<3;i++)G(-60+i*90,360,1,.12*wob(T,.6,i)+.5*k*wob(T,3,i),()=>{rr(-7,0,14,110,6,'#aab4c8',7);el(0,140,34,40,['#ff5a4f','#ffd83b','#18b3a6'][i],8)})},
  bathroom(T,d,k){wall(d?'#24506b':'#9fe3ee',d?'#1c3a52':'#e9f3f7');P(null,5,()=>{for(let i=-9;i<20;i++){c.moveTo(i*140,-900);c.lineTo(i*140,1380)}for(let j=-6;j<10;j++){c.moveTo(-1400,j*140);c.lineTo(2500,j*140)}});
    rr(80,160,360,470,40,d?'#4f86a3':'#e9fbff',14);P('rgba(255,255,255,.6)',0,()=>{c.moveTo(140,420);c.lineTo(300,200);c.lineTo(340,200);c.lineTo(160,470)});rr(40,900,440,60,20,'#fff');P('#fff',9,()=>{c.moveTo(70,960);c.quadraticCurveTo(120,1150,210,1150);c.lineTo(310,1150);c.quadraticCurveTo(400,1150,450,960);c.closePath()});rr(210,1150,100,250,8,'#fff');limb(260,900,320,850,.6,22,'#c9d1e2');const w=(T*.8)%1;el(320,880+w*60,9,13,'#4cc3ff',5);
    rr(800,740,280,280,20,'#fff');P('#fff',9,()=>{c.moveTo(760,1080);c.lineTo(1120,1080);c.quadraticCurveTo(1090,1250,1020,1290);c.lineTo(1020,1420);c.lineTo(860,1420);c.lineTo(860,1290);c.quadraticCurveTo(790,1250,760,1080)});rr(740,1030-46*k,400,56,24,'#fff');
    G(150,860-30*k,.6,.1*wob(T,.7),()=>{el(0,0,70,50,'#ffd83b');el(50,-50,38,36,'#ffd83b');poly([[82,-54],[118,-44],[82,-34]],'#ff8a1c',7);el(58,-58,6,8,INK,0)})},
  'laundry room'(T,d,k){wall(d?'#3a3560':'#d8ccf2',d?'#2a2748':'#a58fd0');rr(-200,300,1500,34,10,d?'#6a4a34':'#c98a4a');for(let i=0;i<6;i++)rr(20+i*190,300-(110+50*rnd(i)),110,110+50*rnd(i),16,['#ff7d6b','#ffd83b','#4cc3ff','#62c455','#ff9fc0','#ff9d3c'][i]);
    for(const x of[-60,390,840]){const m=x==390?1:0;G(x+190,1380,1,(m?.012:.004)*wob(T,m?9:7),()=>{rr(-190,-560-14*k,380,560,26,d?'#8f95b8':'#fff',14);rr(-190,-560-14*k,380,96,26,d?'#757ba3':'#dfe6f2',11);el(-120,-512,24,24,'#ffc21c',8);rr(20,-528,130,34,10,'#2b2840',0);el(0,-230,140,140,'#aab4c8',13);el(0,-230,108,108,d?'#1d3a5e':'#7fd0ff',10);G(0,-230,1,T*(m?6:2.4),()=>{for(let i=0;i<4;i++)G(0,0,1,i/4*TAU,()=>el(52,0,34,22,['#ff5a4f','#ffd83b','#fff','#62c455'][i],7))});P('rgba(255,255,255,.45)',0,()=>{c.arc(0,-230,92,3.5,4.4);c.arc(0,-230,68,4.4,3.5,true)})})}},
  'living room'(T,d,k){wall(d?'#4a2f5e':'#ffd2a6',d?'#33203f':'#b9713f');rr(610,360,470,320,20,'#2b2840',12);const s=Math.floor(T*2.5)%4;rr(636,386,418,268,8,['#5cd0ff','#ff8a5c','#8be08b','#ffd83b'][s],7);G(845,560,.7+.1*wob(T,2),0,()=>star(0,0,100,'#fff',T));glow(845,520,520,['rgba(92,208,255,.25)','rgba(255,138,92,.25)','rgba(139,224,139,.25)','rgba(255,216,59,.25)'][s]);
    for(let i=0;i<3;i++)G(130+i*150,380,1,.03*wob(T,.3,i)+.25*k*(i%2?1:-1),()=>{rr(-55,-70,110,140,8,'#fff');el(0,0,30,34,['#ff7d6b','#18b3a6','#ffb52e'][i],7)});
    rr(-260,900,1600,330,60,d?'#6a4aa0':'#3fa87c');for(let i=0;i<3;i++)rr(-180+i*480,1040-20*k,460,200,40,d?'#7d5bb8':'#55c293');rr(-300,980,170,400,50,d?'#5b3e8e':'#358f69');rr(1210,980,170,400,50,d?'#5b3e8e':'#358f69')},
  street(T,d,k){sky(T,d,k);for(let i=-2;i<6;i++){const h=520+rnd(i+5)*340,x=i*290-60;rr(x,1200-h-14*k*(i%2),280,h+200,6,d?['#3a3470','#4a3a80','#2f3a70'][(i+6)%3]:['#ff9d7a','#ffd27a','#8fd0c8'][(i+6)%3]);for(let a=0;a<2;a++)for(let b=0;b<3;b++)rr(x+40+a*120,1240-h+b*150,80,96,6,d&&Math.sin(T*.7+i*3+a*5+b*7)>-.2?'#ffe08a':d?'#23204a':'#dff6ff',7)}
    rr(-1500,1330,4200,120,0,d?'#6b6884':'#d6d3e0');c.fillStyle=d?'#2f2c48':'#6a6780';c.fillRect(-1500,1450,4200,1000);c.fillStyle='#ffd83b';for(let i=0;i<9;i++)c.fillRect(-700+i*330-(T*60)%330,1760,170,20);
    const q=(T*420)%2600-800;G(q,1330,.8,0,()=>{rr(-180,-110,360,110,30,'#e8432e');P('#bfeaff',9,()=>{c.moveTo(-110,-110);c.lineTo(-70,-190);c.lineTo(70,-190);c.lineTo(120,-110);c.closePath()});for(const x of[-100,100])el(x,4,40,40,INK,6)})},
  park(T,d,k){sky(T,d,k);el(160,1420,900,360,d?'#235a4a':'#7ed36a',9);el(1000,1460,900,330,d?'#1d4d42':'#62c455',9);c.fillStyle=d?'#1a4438':'#4fae48';c.fillRect(-1500,1400,4200,1400);
    for(const[x,s]of[[60,1],[1040,.8]])G(x,1400,s,.02*wob(T,.4,x)+.07*k,()=>{rr(-34,-330,68,340,14,'#8a5a3c');for(const[a,b,r]of[[-110,-380,120],[110,-390,115],[0,-500,150]])el(a+6*wob(T,.5,a),b,r,r*.9,d?'#2f7a56':'#3fb257')});
    for(let i=0;i<5;i++){const x=(i*260+T*70)%1500-200,y=800+90*wob(T,.5,i*2);G(x,y,.8,.2*wob(T,.6,i),()=>{for(const e of[-1,1])el(e*18,0,18*Math.abs(wob(T,3,i))+4,24,['#ff7dc0','#ffd83b','#8fd0ff'][i%3],6);rr(-4,-20,8,40,4,INK,0)})}},
  school(T,d,k){wall('#ffe9b0','#c98a4a');rr(60,220,960,560,14,'#2f7d5b',20);c.save();c.globalAlpha=.85;big('2 + 2 = '+['4','5','?','fish'][Math.floor(T*.7)%4],520,430,104,'#fff',-.02,0);c.restore();for(let i=0;i<3;i++)rr(200+i*110,772-16*k,70,18,6,['#fff','#ffd83b','#ff9fc0'][i],6);clock(950,90,86,T);for(let i=-1;i<4;i++){rr(i*360-60,1180-10*k,300,40,10,'#e8a050');rr(i*360-30,1220,30,260,6,'#b9713f');rr(i*360+180,1220,30,260,6,'#b9713f')}},
  office(T,d,k){wall(d?'#2d3558':'#cfe0ea',d?'#20264a':'#7d8aa5');rr(60,180,420,520,10,d?'#101236':'#8fdcff',14);for(let i=0;i<4;i++)rr(80+i*96,460+60*rnd(i),80,240-60*rnd(i),4,d?'#2a2f66':'#6fa8cf',6);rr(560,860,420,290,18,'#2b2840',12);rr(586,886,368,226,8,'#eafff4',6);P(null,12,()=>{for(let i=0;i<8;i++){const y=1060-90*(.5+.5*wob(T,.35,i*1.3));i?c.lineTo(610+i*46,y):c.moveTo(610,y)}});rr(740,1150,60,50,4,'#2b2840');clock(840,330,110,T*30);rr(-1500,1196,4200,50,8,'#a8653a');rr(-1500,1246,4200,400,0,'#8a5230')},
  shop(T,d,k){wall('#fff0c9','#d3b48a');for(let r=0;r<3;r++){rr(-300,430+r*300,1700,30,6,'#a8653a');for(let i=0;i<13;i++){const h=110+90*rnd(i+r*20),y=430+r*300-h-Math.abs(26*k*wob(T,2,i));rnd(i*3+r)>.5?rr(-280+i*130,y,86,h,10,['#ff7d6b','#18b3a6','#ffd83b','#8a6fe0','#ff9fc0'][(i+r)%5]):el(-236+i*130,y+h/2,44,h/2,['#8be08b','#ffb52e','#5cb8ff'][i%3])}}
    G(540,110,1,.03*wob(T,.5)+.1*k,()=>{rr(-300,-70,600,140,30,'#e8432e');big('SALE',0,6,110,'#fff')})},
  space(T,d,k){c.fillStyle=grad(0,-200,0,1920,'#0d0b2e','#3a1a62');c.fillRect(-1500,-1500,4200,4600);for(let i=0;i<90;i++){const z=1+rnd(i)*4;el((rnd(i+9)*2400-T*z*16+4800)%2400-600,rnd(i+40)*2300-300,z,z,'#fff',0)}
    G(200,330+14*wob(T,.2),1,.35,()=>{el(0,0,150,150,'#ff9d5c');el(-40,-40,34,24,'#e87a3c',0);el(50,40,26,18,'#e87a3c',0);el(0,0,250,46,null,20)});el(960,1560,520,360,'#8a7fc0');el(820,1420,70,30,'#6f64a8',7);el(1040,1380,46,20,'#6f64a8',7);const q=(T*.4)%1;c.save();c.globalAlpha=1-q;limb(1100-q*900,120+q*380,1240-q*900,60+q*380,0,14,'#fff6c9');c.restore()},
  sea(T,d,k){c.fillStyle=grad(0,-200,0,1920,d?'#0b2b52':'#2fc0e0',d?'#050f2a':'#0b4a86');c.fillRect(-1500,-1500,4200,4600);c.save();c.globalAlpha=.16;for(let i=0;i<5;i++)poly([[i*280-60+60*wob(T,.1,i),-300],[i*280+60+60*wob(T,.1,i),-300],[i*280-60,1900],[i*280-340,1900]],'#fff',0);c.restore();
    for(let i=0;i<22;i++){const q=(T*.16*(1+rnd(i))+rnd(i+3))%1;el(rnd(i+11)*1300-110+20*wob(T,.8,i),1900-q*2100,8+16*rnd(i),8+16*rnd(i),'rgba(255,255,255,.35)',5)}
    P('#e8c98a',9,()=>{c.moveTo(-1500,1560);c.quadraticCurveTo(0,1460,540,1540);c.quadraticCurveTo(1100,1600,2700,1500);c.lineTo(2700,2800);c.lineTo(-1500,2800);c.closePath()});for(const x of[30,140,960,1070])for(let j=0;j<5;j++)limb(x+22*wob(T,.4,j+x),1560-j*90,x+22*wob(T,.4,j+1+x),1470-j*90,0,34-j*5,'#2fa36b');
    for(let i=0;i<4;i++){const e=i%2?1:-1,x=((T*(90+30*i)+i*500)%1900)-400;G(e>0?x:1080-x,300+i*200+20*wob(T,.6,i),[e*.7,.7],0,()=>{const col=['#ff8a1c','#ffd83b','#ff7dc0','#8be08b'][i];poly([[-70,0],[-130,-46],[-130,46]],col);el(0,0,84,52,col);el(44,-10,12,14,'#fff',5);el(48,-10,5,6,INK,0)})}},
  'inside the body'(T,d,k){c.fillStyle=grad(0,0,0,1920,'#c23a5a','#5b1030');c.fillRect(-1500,-1500,4200,4600);for(let i=0;i<9;i++){const r=1500-((i*170+T*90)%1500);el(540,760,r,r*1.15,i%2?'rgba(255,120,140,.35)':'rgba(90,10,40,.3)',0)}
    for(let i=0;i<16;i++){const q=(T*.22+rnd(i))%1,x=rnd(i+30)*1300-110,y=2000-q*2300;G(x,y,.6+rnd(i+8)*.6,T*.8+i,()=>{el(0,0,64,44,'#ff5a6b',8);el(0,0,30,18,'#c7304a',0)})}},
  nowhere(T,d,k){const[a,b]=[['#8a1f3d','#ff7a5c'],['#2a2766','#7d5bd6'],['#0f6e74','#4fd6b8'],['#b8620e','#ffd257']][(NOW.number||0)%4];bg(a,b);c.save();c.globalAlpha=.16;for(let i=0;i<14;i++)G(540,820,1,i/14*TAU+T*.12,()=>poly([[0,0],[1800,-190],[1800,190]],'#fff',0));c.restore();for(let i=0;i<14;i++)star(rnd(i)*1300-110,(rnd(i+5)*2000+T*40)%2000-40,14+20*rnd(i+9)+10*k,'rgba(255,255,255,.5)',T+i)}};
function clock(x,y,r,t){G(x,y,1,0,()=>{el(0,0,r,r,'#fff',12);P(null,10,()=>{c.moveTo(0,0);c.lineTo(Math.cos(t*.9-1.57)*r*.75,Math.sin(t*.9-1.57)*r*.75);c.moveTo(0,0);c.lineTo(Math.cos(t*.12-1)*r*.5,Math.sin(t*.12-1)*r*.5)});el(0,0,9,9,INK,0)})}
const FLOATS={space:1,sea:1,'inside the body':1,nowhere:1},COUNTER={kitchen:1140,office:1200,car:1350};
// Inside a car we look in through the front window: the road runs away behind the seats, and the dashboard is in front of everybody.
PLACES.car=(T,d,k)=>{sky(T,d,k);c.fillStyle=d?'#26304f':'#7fc96a';c.fillRect(-1500,900,4200,900);poly([[430,900],[650,900],[1250,1500],[-170,1500]],d?'#3a3f5c':'#7d8aa5',0);
  for(let i=0;i<5;i++){const f=((T*1.1+i/5)%1)**2,y=900+f*560,w=6+34*f;poly([[540-w/2,y],[540+w/2,y],[540+w*.65,y+20+90*f],[540-w*.65,y+20+90*f]],'#fff6d8',0)}
  for(let i=0;i<6;i++){const f=((T*.9+i/6)%1)**2,g=i%2?1:-1;G(540+g*(150+760*f),905+320*f,.15+1.1*f,0,()=>{rr(-16,-120,32,130,6,'#7a4a34',9);el(0,-190,90,110,d?'#1f5a3c':'#2f9a4e')})}
  c.save();c.beginPath();c.rect(-1500,-1500,4200,4000);c.roundRect(60,330,960,640,90);c.clip('evenodd');c.fillStyle=d?'#3b2a52':'#8f6fc0';c.fillRect(-1500,-1500,4200,4000);c.restore();
  P(null,14,()=>c.roundRect(60,330,960,640,90));for(const x of[290,800]){rr(x-190,720,380,900,70,d?'#6a3444':'#d9576a',14);rr(x-110,590,220,170,50,d?'#7a3c4e':'#e8707f',13)}
  rr(450,250,180,76,26,'#2b2840',12);rr(466,264,148,48,14,'#bfeaff',0)};
const FRONT={car(T,d,k){rr(-900,1330,2900,900,60,d?'#3a3560':'#5b5f8a',15);rr(-900,1330,2900,60,30,d?'#4d4780':'#7a7fb0',12);for(const x of[120,960]){el(x,1480,60,60,'#2b2840',12);for(let i=-1;i<2;i++)rr(x-38,1476+i*24,76,8,4,'#aab4c8',0)}
  G(800,1500,1,.12*wob(T,.9)+.5*k*wob(T,6),()=>{P(null,58,()=>c.arc(0,0,170,0,TAU));c.strokeStyle='#6d7fae';c.lineWidth=32;c.beginPath();c.arc(0,0,170,0,TAU);c.stroke();rr(-160,-20,320,40,18,'#6d7fae',11);rr(-20,0,40,160,18,'#6d7fae',11);el(0,0,54,54,'#ffd83b',11)})}};

// ---- one shot ----
const SIZE={small:.62,big:1.1,giant:2.1};
function play(s,book){return(t,T,p,w)=>{NOW=s;if(s.end)return goodbye(s,t,T,p);
  const long=p>0?t/p:3,e=s.number==0?.12:Math.max(.12,Math.min(s.when?w(s.when,long*.35):long*.35,long*.75)); // when it happens
  const k=hit(t,e,.5),on=t>=e,d=s.thing&&book[s.thing],who=s.who!='nobody'&&s.who,cam_=s.camera||'push in',does=s.does||'stands',td=s.thing_does||'sits',face={...(FEEL[s.feels]||FEEL.calm)};
  const floats=FLOATS[s.place],giant=s.size=='giant',near=cam_=='close on face'&&who,close=cam_=='close on thing'&&d;
  const held=d&&who&&!giant&&!near&&!close&&['holds','eats','throws','hugs'].includes(does);
  // where they are
  let px=d&&!giant&&!held?(s.place=='car'?290:320):540,py=s.place=='car'&&!held?1740:1640,ps=d&&!giant&&!held?1.12:1.25,S=(SIZE[s.size]||.8)*(who&&!giant?1:1.35),x=who?800:540,y=(COUNTER[s.place]||1150),r=0,a=1,q=0,flat_=1;
  if(giant){x=540;y=1180;S=who?1.9:2}
  if(giant&&who){py=1700;ps=.95;px=300}
  if(!who&&d){if(s.place=='car')x=800;else y=1130}
  if(close){x=540;y=1120;S=1.95;}
  const by=y; let gulp=0,extra=null,many=0,burn=0,puddle=0,boom=-1,stink=0,splash=-1,talk=s.speaker=='thing';
  const u=t-e,g=back(at(t,e,.4));
  if(floats)y+=26*wob(T,.35);
  if(td=='falls'){const f=cl((t-e+.42)/.42);y=mix(-250,by,f*f);r=(1-f)*1.2;q=1.4*hit(t,e,.35)}
  if(td=='flies in'){const f=out(at(t,e-.3,.6));x=mix(1700,x,f);y=mix(y-500,y,f)+(f<1?0:16*wob(T,1));r=.5*(1-f)}
  if(td=='grows'){S*=mix(.35,1.35,g);q=.5*k}
  if(td=='shrinks')S*=mix(1.2,.32,io(at(t,e,.5)));
  if(td=='swallows'){gulp=cl((t-e+.45)/.35)*(1-cl((t-e-.35)/.2));const full=on?back(cl((u-.45)/.35)):0;S*=1+.3*full;q=.8*full*Math.abs(wob(T,1.6))*.4}
  if(td=='shakes'){x+=(on?16:4)*wob(T,14);r=.08*wob(T,11)}
  if(td=='spins')r=on?(t-e)*7:.05*wob(T,1);
  if(td=='floats away'){y-=on?u*u*160+u*120:0;x+=30*wob(T,.5);r=.12*wob(T,.5)}
  if(td=='chases'){const f=p;if(who){px=mix(500,1000,f);x=px-430}else x=mix(150,1050,f);y+=-Math.abs(46*wob(T,1.8))}
  if(td=='hits'&&who){const f=cl((t-e+.3)/.3);x=mix(x+260,px+190,f*f)+(on?170*out(at(t,e,.5)):0);r=on?.5*out(at(t,e,.5)):-.2*f}
  if(td=='melts'){flat_=mix(1,.22,io(at(t,e,1)));puddle=io(at(t,e,1))}
  if(td=='hides')y=by+400*S*(1-.55*g);
  if(td=='multiplies')many=on?Math.min(11,Math.floor(u*9)+1):0;
  if(td=='explodes'){boom=u;if(on)a=0}
  if(td=='burns')burn=g; if(td=='stinks')stink=1; if(td=='splashes'){splash=u;q=.8*k}
  if(td=='talks')talk=1; if(td=='jumps')y-=Math.abs(150*wob(T,1.1));
  if(td=='runs'){x=who?mix(560,1150,p):mix(140,1100,p);y-=Math.abs(60*wob(T,2.4))}
  if(td=='breaks'&&on)a=0;
  const focus=close||near||giant?540:who&&d&&!held?560:who?cl(px,440,640):540;
  // the person
  const shake=cam_=='shake'?34:0;let A=[[-150,-250,.2],[150,-250,-.2]],lean=0,walk=0,down=0,stuck=0,hx=0;
  const look=d&&!face.look?[near?.8:cl((x-px)/420,-1,1),cl((y-200*S-900)/600,-1,1)]:face.look||[.4*wob(T,.25),0];
  if(does=='walks'){walk=1;if(td!='chases')px=mix(px-260,px+40,out(p));A=[[-130+60*wob(T,1.1),-260,.2],[130+60*wob(T,1.1),-260,-.2]]}
  if(does=='runs'){walk=1.6;lean=.13;if(td!='chases')px=mix(200,d&&!giant?420:880,p);A=[[-140+110*wob(T,2),-330,.4],[140+110*wob(T,2),-330,-.4]];py-=Math.abs(40*wob(T,2.2))}
  if(does=='jumps'){const h=on?Math.abs(Math.sin(u*4.2))*Math.exp(-u*.7):0;py-=h*260;A=[[-190,-560-60*h,.2],[190,-560-60*h,-.2]]}
  if(does=='falls'){const f=cl((t-e)/.4);lean=-1.35*f*f;py=mix(py,py-60,f);px+=160*f;A=[[-200,-560,.2],[200,-560,-.2]]}
  if(does=='points')A=[[-150,-250,.2],[230+10*wob(T,2),-470,-.05]];
  if(does=='cheers')A=[[-190,-700+30*wob(T,2),.1],[190,-700+30*wob(T,2,1),-.1]];
  if(does=='shakes')px+=9*wob(T,13);
  if(does=='cries')face.cry=1,A=[[-70,-560,.5],[70,-560,-.5]];
  if(does=='thinks')A=[[-150,-250,.2],[70,-520,-.6]];
  if(does=='looks closely'){lean=.1;A=[[-150,-250,.2],[120,-400,-.4]]}
  if(does=='grabs its head'||does=='panics')A=[[-150,-650+18*wob(T,5),.35],[150,-650+18*wob(T,5,1),-.35]];
  if(does=='hides'){py+=on?0:0;down=1}
  if(does=='is stuck'){ps*=.92;py=1760+10*wob(T,1.4);A=[[-150,-430+16*wob(T,1.1),.5],[150,-430+16*wob(T,1.1,1),-.5]];stuck=1}
  let hold=null;
  if(held&&does=='holds')A=[[-90,-380,.3,()=>0],[90,-380,-.3]],hold=[0,-330];
  if(held&&does=='hugs'){const q_=.5+.5*wob(T,1.2);A=[[-60,-330+14*q_,.55],[60,-300+14*q_,-.55]];hold=[10,-265];lean=.05*wob(T,.6)}
  if(held&&does=='eats'){const b=.5+.5*wob(T,1.4);A=[[-150,-250,.2],[70,-430-90*b,-.4]];hold=[70,-400-90*b];face.mouth=b>.6?'o':'puff';if(b<=.6)face.puff=.8}
  if(held&&does=='throws'){const f=on?u:0;A=[[-150,-300,.2],[on?250:-60,on?-520:-700,-.2]];hold=on?null:[-60,-700];if(on){x=px+200+f*1500;y=1000-f*700+f*f*900;r=f*9}}
  if(td=='hits'&&who&&on){lean=-.3*out(at(t,e,.3));px-=90*out(at(t,e,.3))}
  // the camera
  const fx=focus,fy=close?760:900;
  const z={'push in':mix(1,1.12,io(p)),'zoom in':mix(1,1.42,io(at(t,e,.35))),'zoom out':mix(who&&d&&!held?1.22:1.5,1,out(at(t,e-.2,.6))),still:1.04+.02*wob(T,.1)}[cam_]||mix(1,1.1,io(p));
  cam(mix(540,fx,.5),mix(800,fy,z>1.2?.5:0),z,shake*(.25+k)+({explodes:60,falls:22,hits:46,breaks:40}[td]||0)*k+({falls:34,jumps:14}[does]||0)*k,T);
  (PLACES[s.place]||PLACES.nowhere)(T,s.night,k);
  if(near){face.look=look;bigFace(540,820,2.75+.25*io(at(t,e,.4)),s.who,face,T);if(d)thing(d,930,1180,.62,{T,alive:s.alive,feels:s.alive?'calm':'',r:.08*wob(T,.7),squash:.6*k,talk})}
  else{
    if(who&&giant)drawThing();
    const table=d&&!held&&!floats&&!COUNTER[s.place]&&!['chases','runs','flies in','floats away','jumps','hits'].includes(td)&&!giant&&!close;
    if(who&&!close)person_();
    if(d&&!(who&&giant)&&!hold)drawThing();
    const more=s.also&&book[s.also];if(more&&td=='swallows'){const f=cl((t-e+.1)/.45),g_=f*f*(3-2*f);if(f<1)thing(more,mix(who?430:200,x,g_),mix(1500,y-190*S,g_)-260*Math.sin(Math.PI*g_),.62*(1-.8*g_),{T,r:5*g_})}else if(more&&!close&&!giant&&!floats&&!FRONT[s.place])thing(more,hold?830:545,COUNTER[s.place]&&!who?by:1660,.62,{T,squash:.4*k,r:.03*wob(T,.7)});
    if(!close&&FRONT[s.place])FRONT[s.place](T,s.night,k);
    if(table||td=='hides'&&!close){const tw=Math.max(300,420*S);if(!COUNTER[s.place]||td=='hides'){rr(x-tw/2+40,by+30,34,520,8,'#7a4a34');rr(x+tw/2-74,by+30,34,520,8,'#7a4a34');if(td=='hides')rr(x-tw/2,by+20,tw,460,16,'#a8653a');rr(x-tw/2-20,by-6,tw+40,48,16,'#c98a4a')}}
    if(stuck){const L=px-250,R=px+250;P('#d9a066',14,()=>{c.moveTo(L,1330);c.lineTo(R,1330);c.lineTo(R-46,1830);c.lineTo(L+46,1830);c.closePath()});c.save();c.beginPath();c.moveTo(L,1330);c.lineTo(R,1330);c.lineTo(R-46,1830);c.lineTo(L+46,1830);c.clip();for(let j=0;j<6;j++)for(let i=0;i<8;i++)rr(L+10+i*66+(j%2)*33,1392+j*76,48,42,14,j%2?'#a8653a':'#b87a48',7);c.restore();rr(L-26,1296,R-L+52,64,30,'#e8b67a',14);for(const g of[-1,1])el(px+g*150,1322,46,36,SKIN,9)}
    if(down){rr(px-280,1180,560,700,40,'#8a5a3c');for(let i=0;i<4;i++)rr(px-250+i*130,1210,110,620,20,'#a8703f',7)}}
  function person_(){const f={...face,look,t:T};if(s.speaker==s.who&&s.who!='narrator')f.mouth=Math.abs(wob(T,3.1))>.45?'o':'smile';
    if(does=='sleeps'){Object.assign(f,{eyes:on&&s.feels=='scared'?'wide':'shut',mouth:'o'})}
    people(s.who,px,py,ps,{t:T,walk,lean,arms:A,face:f});
    if(hold&&does=='hugs'){for(let i=0;i<5;i++){const v=(T*.45+i/5)%1;G(px+(i%2?1:-1)*(150+60*i%170)*ps,py-(300+620*v)*ps,(1-v*.6)*1.5,.2*wob(T,.7,i),()=>P('#ff5a7a',8,()=>{c.moveTo(0,34);c.bezierCurveTo(-70,-14,-34,-60,0,-24);c.bezierCurveTo(34,-60,70,-14,0,34)}))}}
    if(hold)thing(d,px+hold[0]*ps,py+hold[1]*ps+90*S,Math.min(.85,S)*(does=='hugs'?1.05:.85),{T,alive:s.alive,feels:s.alive?'calm':'',r:.06*wob(T,.8),squash:k,talk});
    const hy=py-640*ps*(s.who=='kid'?.74:1);if(f.cry)for(const g of[-1,1])for(let i=0;i<4;i++){const v=(T*1.1+i/4)%1;el(px+g*(70+120*v)*ps,hy+(20+v*v*420)*ps,13*ps,17*ps,'#5cc8ff',6)}
    if(does=='sleeps')zzz(px+130,hy-90,T);if(does=='runs')speed(t);if(does=='thinks')G(px+190,hy-220,.9+.05*wob(T,.8),0,()=>{cloud(0,0,1.1);big('?',0,10,120,'#7d5bd6',.1*wob(T,1),0)})}
  function drawThing(){const o={T,gulp,alive:s.alive,feels:s.thing_feels||'calm',talk,r,squash:q,flat:flat_};
    if(stink)smoke(x,y-300*S,T,7,'#8fbf3a',.9);if(puddle)el(x,by,260*S*puddle,34*puddle,d[0].color);
    if(boom>=0){if(boom<.9){ball(x,y-190*S,(120+330*out(boom/.5))*S*.75,T);}smoke(x,y-100,T,8,'#4a4458',1.4)}
    if(td=='breaks'&&on)d.forEach((h,i)=>{const v=rnd(i)*TAU,o2={...h};G(x+Math.cos(v)*u*620,y-180*S+Math.sin(v)*u*500+u*u*900,S*.9,u*6*(i%2?1:-1),()=>shape({...o2,x:0,y:0}))});
    if(a>0){thing(d,x,y,S,o);for(let i=0;i<many;i++){const[mx,my]=[[960,560],[700,600],[130,420],[420,380],[960,240],[700,300],[130,180],[420,150],[960,1560],[660,1560],[110,1560]][i];thing(d,mx,my+20*wob(T,.8,i),.5*back(cl(u*9-i)),{...o,r:.12*wob(T,.9,i)})}}
    if(burn){fire(x,y-20,330*S*burn,460*S*burn,T);glow(x,y-200,600,'rgba(255,150,40,.4)')}
    if(splash>=0&&splash<1.6)drops(x,y-200*S,splash,22,900,{g:1500});if(td=='hits'&&k>.1)for(let i=0;i<6;i++){const v=i/6*TAU;star(px+150+Math.cos(v)*220*(1.2-k),900+Math.sin(v)*220*(1.2-k),40*k+8,'#ffd83b',T)}
    if(td=='glows'&&on){c.save();c.globalCompositeOperation='screen';glow(x,y-190*S,520*S*g,'rgba(255,240,150,.85)');c.restore()}}
  c.setTransform(1,0,0,1,0,0);if(boom>=0&&boom<.12)flash(.7*(1-boom/.12));
  if(s.shout){const n=s.shout.length;c.save();big(s.shout,540,270,Math.min(210,1500/Math.max(4,n))*back(at(t,e,.25))*(1+.02*wob(T,3)),'#ffe100',-.05+.015*wob(T,2),30);c.restore()}
  flat();vig(s.night?.4:.22)}}
function bigFace(x,y,s,who,f,T){G(x,y,s,.03*wob(T,.6),()=>{const o=(CAST[who]||CAST.you);rr(-46,110,92,90,20,f.skin||SKIN,7);P({mom:'#e8558a',dad:'#4f7fd6',grandma:'#9a6fd0',kid:'#ffb52e',friend:'#ff7a3c',boss:'#3b3f55'}[who]||'#18b3a6',7,()=>{c.moveTo(-90,170);c.quadraticCurveTo(0,215,90,170);c.quadraticCurveTo(210,190,230,520);c.lineTo(-230,520);c.quadraticCurveTo(-210,190,-90,170)});o[1](0,0,1,{...f,t:T});if(f.cry)for(const g of[-1,1])for(let i=0;i<3;i++){const v=(T*.9+i/3)%1;el(g*(62+30*v),40+v*150,12,16,'#5cc8ff',5)}})}

const PICTURES={};
function goodbye(s,t,T,p){cam(540,800,1+.06*io(p),0,T);PLACES.nowhere(T,0,0);CAST.you[0](540,1760,1.15,{t:T,arms:[[-190,-700+30*wob(T,2),.1],[190,-700+30*wob(T,2,1),-.1]],face:{...FEEL.happy,t:T}});
  const g=back(cl(t/.3)),pic=PICTURES[s.picture];G(540,350,g,0,()=>{if(pic){el(0,0,190,190,'#fff',14);c.save();c.beginPath();c.arc(0,0,180,0,TAU);c.clip();c.drawImage(pic,-180,-180,360,360);c.restore()}else star(0,0,170,'#ffd83b',T)});
  big(s.end,540,640,Math.min(110,1500/Math.max(5,s.end.length))*g,'#fff');const b=1+.05*wob(T,1.5)-.12*hit(t,.7,.3);if(s.end!='SUBSCRIBE')G(540,790,b,0,()=>{rr(-270,-62,540,124,62,'#e8432e',12);big('SUBSCRIBE',0,4,72,'#fff')});vig(.2)}
// ---- a sheet from the sketchbook, for looking at it ----
function sheet(d,alive){flat();c.fillStyle='#ffffff';c.fillRect(0,0,W,H);thing(d,540,1300,2.1,{T:0,alive,feels:'calm'})}
window.open_=async job=>{SHOTS.length=0;for(const s of job.shots)if(s.picture){const i=new Image();i.src=s.picture;await i.decode();PICTURES[s.picture]=i}job.shots.forEach((s,i)=>{s.number=i;SHOTS.push(play(s,job.book))});start(job.timeline)};
