// The director. It turns the choices for a line (see cartoon.py) into an acted-out picture:
// {place, night, who, does, feels, thing, thing_does, size, alive, camera, when, shout, speaker, also}
const FEEL={
  happy:{eyes:'open',mouth:'smile',brow:-.2},scared:{eyes:'wide',mouth:'scream',brow:-1,sweat:1},angry:{eyes:'open',mouth:'grit',brow:1.2,red:.5},
  sad:{eyes:'half',lid:.1,mouth:'wob',brow:-1,cry:1},surprised:{eyes:'wide',mouth:'o',brow:-.5},tired:{eyes:'half',lid:.45,mouth:'flat',brow:-.4},
  disgusted:{eyes:'half',lid:.2,mouth:'wob',brow:.7,skin:'#c3d99a'},proud:{eyes:'half',lid:.15,mouth:'smirk',brow:.3},
  embarrassed:{eyes:'open',mouth:'wob',brow:-.8,red:.9,look:[-.9,.4]},calm:{eyes:'open',mouth:'smirk'}};
const people=(who,x,y,s,o)=>guy(x,y,s*(who=='kid'?.74:1),o,LOOKS[who]||LOOKS.you);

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
// Artwork from elsewhere, {art: address}, gets the same thick outline as everything here, and is kept ready to be drawn.
async function outline_art(d){const i=new Image();i.src=d.art;await i.decode();const z=720,m=24,g=(w=z+2*m)=>Object.assign(document.createElement('canvas'),{width:w,height:w}),a=g(),b=g(),A=a.getContext('2d'),B=b.getContext('2d');
  A.drawImage(i,m,m,z,z);const p=A.getImageData(0,0,a.width,a.width).data;let x0=1e9,y0=1e9,x1=0,y1=0;for(let y=0;y<a.width;y+=2)for(let x=0;x<a.width;x+=2)if(p[(y*a.width+x)*4+3]>40){x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y)}
  let n=0,m3=[0,0,0];for(let i=0;i<p.length;i+=404)if(p[i+3]>200){n++;for(const j of[0,1,2])m3[j]+=p[i+j]}
  const S=g(),Q=S.getContext('2d');Q.drawImage(a,0,0);Q.globalCompositeOperation='source-in';Q.fillStyle=INK;Q.fillRect(0,0,S.width,S.width);for(let k=0;k<20;k++)B.drawImage(S,14*Math.cos(k/20*TAU),14*Math.sin(k/20*TAU));B.drawImage(a,0,0);
  d.tone=`rgb(${m3.map(v=>Math.round(v/(n||1)))})`;d.pic=b;d.box=[Math.max(0,x0-15),Math.max(0,y0-15),x1-x0+30,y1-y0+30]}
function thing(d,x,y,s,o={}){if(d&&d.pic){const q=o.squash||0,[a,b,w,h]=d.box,k=400/Math.max(w,h);return G(x,y,s,o.r||0,()=>{c.scale(1+q*.22,(1-q*.22)*(o.flat??1));c.drawImage(d.pic,a,b,w,h,-w*k/2,-h*k,w*k,h*k)})}
  if(!d||!d.length)return;const b=bounds(d),k=400/Math.max(b.w,b.h),T=o.T||0,q=o.squash||0;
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

// ---- props that an action brings along ----
const FLOOR=1600;
const ground=(x,y,w,a=1)=>{c.save();c.globalAlpha=.24*a;el(x,y,w,w*.13,INK,0);c.restore()}; // the shadow that puts somebody on the floor
const puff=(x,y,u,n=5)=>{if(u>0&&u<.7)for(let i=0;i<n;i++){const v=u/.7,g=(i-(n-1)/2)/n*2;c.save();c.globalAlpha=1-v;el(x+g*230*out(v),y-60*v*(1-Math.abs(g)),30+26*v,24+20*v,'#f4ecdf',6);c.restore()}};
const knocks=(x,y,k,d=1)=>{if(k>.12)for(const q of[-.8,0,.8])G(x,y,1,q+(d<0?Math.PI:0),()=>line(13,()=>{c.moveTo(60,0);c.lineTo(60+80*k,0)},'#ffe14a'))};
const inside=(f,g)=>{c.save();c.beginPath();f();c.clip();g();c.restore()};
// A door: its middle at x, standing on y; open 0..1; peek draws who looks through its round window; hinge 1 = on the right
function doorway(x,y,h,o={}){const w=400,k=o.open||0;rr(x-w/2-34,y-h-34,w+68,h+34,12,'#fff3dc',10);
  inside(()=>c.rect(x-w/2,y-h,w,h),()=>{c.fillStyle=grad(0,y-h,0,y,'#fff6c4','#ffc561');c.fillRect(x-w/2,y-h,w,h);if(o.inside)o.inside()});P(null,10,()=>c.rect(x-w/2,y-h,w,h));
  c.save();c.translate(x+w/2,0);c.transform(1-.82*k,.16*k,0,1,0,0);c.translate(-w,0);rr(0,y-h,w,h,8,o.col||'#3b8fc4',10);for(const q of[.44,.17])rr(50,y-h*q,w-100,h*(q>.2?.22:.12),10,'#54a8dc',7);
  inside(()=>c.arc(w/2,y-h+190,104,0,TAU),()=>{c.fillStyle=k?'#ffe9a0':'#23305e';c.fillRect(0,y-h,w,400);c.translate(w/2,y-h+190);if(o.peek)o.peek()});el(w/2,y-h+190,104,104,null,14);line(9,()=>{c.moveTo(w/2-60,y-h+150);c.lineTo(w/2-24,y-h+114)},'#ffffff');
  if(o.lock)o.lock(w);else el(44,y-h*.4-160,20,20,'#ffd83b',8);c.restore()}
const padlock=(x,y,k)=>G(x,y,1,0,()=>{line(38,()=>{c.moveTo(-38,-20-34*(1-k));c.arc(0,-66-34*(1-k),38,Math.PI,TAU);c.lineTo(38,-20)});line(20,()=>{c.moveTo(-38,-20-34*(1-k));c.arc(0,-66-34*(1-k),38,Math.PI,TAU);c.lineTo(38,-20)},'#cfd6e4');rr(-72,-34,144,116,20,'#ffd83b',11);el(0,14,15,15,INK,0);rr(-7,14,14,36,4,INK,0)});
const chain=(x1,y1,x2,y2,k)=>{const n=9;for(let i=0;i<=n*k;i++)el(mix(x1,x2,i/n),mix(y1,y2,i/n)+18*Math.sin(i/n*3.14),19,11,null,i%2?9:13)};
// An armchair; seat = how high one sits in it. f draws who sits there.
function armchair(x,y,s,seat,f){const h=seat-450;G(x,y,s,0,()=>{ground(0,0,260);for(const e of[-1,1])rr(e*160-20,-40,40,44,6,'#7a4a34',8);rr(-190,-800-h,380,560,90,'#c23a6e',11);rr(-150,-760-h,300,420,70,'#e8558a',8);for(const[a,b]of[[-70,-640],[70,-640],[0,-560]])el(a,b-h,10,10,'#c23a6e',5);rr(-200,-420-h,400,390+h,40,'#c23a6e',11);rr(-176,-450-h,352,110,44,'#ff7fae',10)});f&&f();G(x,y,s,0,()=>{for(const e of[-1,1])rr(e*212-48,-560-h,96,530+h,46,'#e8558a',11)})}
const giftbox=(x,y,s,r=0)=>G(x,y,s,r,()=>{rr(-90,-140,180,140,12,'#ff7ab0',10);rr(-104,-176,208,56,12,'#ff9fc8',10);rr(-18,-176,36,176,0,'#ffd83b',7);for(const e of[-1,1])P('#ffd83b',8,()=>{c.moveTo(0,-176);c.bezierCurveTo(e*20,-260,e*110,-250,e*84,-196);c.quadraticCurveTo(e*50,-172,0,-176)})});
const lens=(x,y,T)=>{limb(x,y+110,x+34,y+230,0,24,'#7a4a34');el(x,y,92,92,'rgba(214,242,255,.55)',18);line(9,()=>c.arc(x,y,68,3.4,4.4),'#ffffff')};
// Arms for a thing that has to act: from its sides to where its hands are, [x, y, bend, hand], in the color of its body, with white gloves.
const size=d=>{const b=d.pic?{w:d.box[2],h:d.box[3]}:bounds(d),k=400/Math.max(b.w,b.h);return[b.w*k,b.h*k]};
const stand=(x,y,w)=>G(x,y,1,0,()=>{DARK=NOW.night?1:0;(STAND[ON[NOW.place]||'table'])(w);DARK=0});
function rubber(d,x,y,S,hands){const[w,h]=size(d),big_=[...d].sort((p,q)=>q.w*q.h-p.w*p.h)[0],z=cl(S,.6,1.5);hands.forEach((q,i)=>{if(!q)return;const e=q[4]||(i?1:-1),X=x+e*w*S*.36,Y=y-h*S*.42,[ax,ay,n,k]=q,mx=(X+ax)/2+(ay-Y)*n,my=(Y+ay)/2-(ax-X)*n,r=Math.atan2(ay-my,ax-mx);
  limb(X,Y,ax,ay,n,30*z,TONE(big_.color,-.1));G(ax,ay,1.12*z,0,()=>hand(0,0,r,k||'rest',-e,'#ffffff'))})}

// ---- how somebody stands who only feels something, [arms, lean, head up or down, tilt] ----
const STANCE={happy:[[[-176,-330,.25,'open'],[176,-330,-.25,'open']],0,-6,.04],scared:[[[-136,-560,.62,'open'],[136,-560,-.62,'open']],-.05,6,0],angry:[[[-122,-286,.85,'fist'],[122,-286,-.85,'fist']],.05,12,0],
  sad:[[[-112,-232,.06],[112,-232,-.06]],.03,30,.1],surprised:[[[-196,-470,.35,'open'],[196,-470,-.35,'open']],-.06,-10,0],tired:[[[-104,-216,.02],[104,-216,-.02]],.07,34,.14],disgusted:[[[-150,-300,.3],[206,-520,-.25,'open']],-.1,0,-.12],
  proud:[[[-122,-286,.85,'fist'],[122,-286,-.85,'fist']],-.06,-14,-.05],embarrassed:[[[-128,-250,.1],[128,-700,-.55,'rest']],-.03,14,-.1],calm:[[[-150,-250,.2],[150,-250,-.2]],0,0,0]};
// These cannot be told from a face alone, so the camera shows all of it.
const WHOLE=new Set(['pushes','pulls','locks the door','knocks','gives','climbs','digs','sits down','hugs','is stuck','falls','throws','hides']);
const TOGETHER=new Set(['climbs on','opens the door','knocks at the door','grabs','hides behind','follows','sits in your chair','waves','chases','hits']);
// Here the person needs the whole stage, so the thing only looks on.
const OWN=new Set(['pushes','pulls','locks the door','knocks','gives','climbs','sleeps','is stuck','hides']);

// ---- one shot ----
const SIZE={small:.62,big:1.1,giant:2.1};
function play(s,book){return(t,T,p,w)=>{NOW=s;if(s.end)return goodbye(s,t,T,p);
  const long=p>0?t/p:3,e=s.number==0?.12:Math.max(.12,Math.min(s.when?w(s.when,long*.35):long*.35,long*.75)); // when it happens
  const k=hit(t,e,.5),on=t>=e,u=t-e,d=s.thing&&book[s.thing],who=s.who!='nobody'&&s.who,does=s.does||'stands',td=!d||who&&TOGETHER.has(s.thing_does)&&OWN.has(does)?'sits':s.thing_does||'sits',face={...(FEEL[s.feels]||FEEL.calm)};
  const wide=who&&WHOLE.has(does)||TOGETHER.has(td),cam_=wide&&/^close/.test(s.camera)?'zoom in':s.camera||'push in',seat=s.place=='car';
  const floats=FLOATS[s.place],giant=s.size=='giant'&&!TOGETHER.has(td)&&!(who&&['pushes','pulls','locks the door','knocks','gives','climbs','sleeps'].includes(does)),near=cam_=='close on face'&&who,close=cam_=='close on thing'&&d;
  const held=d&&who&&!giant&&!near&&!close&&(['holds','eats','throws','hugs'].includes(does)||does=='gives'&&!s.alive&&!book[s.also]);
  const more=!near&&!close&&s.also&&book[s.also],[dw,dh]=d?size(d):[400,400],ready=u<0?cl((u+.28)/.28):0,g=back(at(t,e,.4)); // ready: the moment before, when a body gathers itself
  // where they are
  let px=d&&!giant&&!held?(seat?290:310):540,py=seat&&!held?1740:FLOOR,ps=d&&!giant&&!held?1.12:1.25,S=(SIZE[s.size]||.8)*(who&&!giant?1:1.35),x=who?800:540,y=(COUNTER[s.place]||1110),r=0,a=1,q=0,flat_=1;
  if(giant){x=540;y=1180;S=who?1.9:2;if(who){py=1700;ps=.95;px=300}else S=1.9}
  if(TOGETHER.has(td)||s.size=='giant'&&!giant)S=cl(S,.85,1.1);
  if(!who&&d&&!giant){if(seat)x=800;else y=COUNTER[s.place]||1120}
  if(close){x=540;y=1120;S=1.95}
  if(more&&!held&&!giant&&!seat&&td!='swallows'){if(who){px=230;ps=1.02;x=850;S=Math.min(S,.82)}else{x=770;S=Math.min(S,1.1)}} // Three beside each other, and room for all.
  let stands=d&&!held&&!floats&&!COUNTER[s.place]&&!giant,prop=null,behind=null,hands=null,onto=null,before=false;
  const by=y; let gulp=0,many=0,burn=0,puddle=0,boom=-1,stink=0,splash=-1,talk=s.speaker=='thing';
  if(floats)y+=26*wob(T,.35);if(s.alive)q+=.05*wob(T,.7);
  const low=(z=1.5)=>{y=floats?1240:FLOOR;S=Math.min(S*z,640/dh,600/dw);stands=false}; // Down on the floor a thing is bigger, so that it stays above the words.
  if(td=='falls'){const f=cl((u+.42)/.42);y=mix(-250,by,f*f);r=(1-f)*1.2;q=u<0?-.6*f:1.5*hit(t,e,.35)}
  if(td=='flies in'){const f=out(at(t,e-.3,.6));x=mix(1700,x,f);y=mix(y-500,y,f)+(f<1?0:16*wob(T,1));r=.5*(1-f);stands=false}
  if(td=='grows'){S*=mix(.35,1.35,g);q=.5*k+.7*ready}
  if(d&&d.pic&&who&&!giant&&!held&&!close)S=Math.min(S,470/dw); // Artwork must not run off the edge.
  if(td=='shrinks')S*=mix(1.2,.32,io(at(t,e,.5)));
  if(td=='swallows'){gulp=cl((u+.45)/.35)*(1-cl((u-.35)/.2));const full=on?back(cl((u-.45)/.35)):0;S*=1+.3*full;q=.8*full*Math.abs(wob(T,1.6))*.4}
  if(td=='shakes'){x+=(on?16:4)*wob(T,14);r=.08*wob(T,11)}
  if(td=='spins'){r=on?u*7:-.5*ready+.05*wob(T,1);const m=dh*S/2;x-=m*Math.sin(r);y-=m*(1-Math.cos(r))+(on?40:0)}
  if(td=='floats away'){y-=on?u*u*160+u*120:0;x+=30*wob(T,.5);r=.12*wob(T,.5);stands=false}
  if(td=='chases'){low(1.6);if(who){px=mix(620,900,p);x=px-450}else x=mix(150,1050,p);const h=Math.abs(wob(T,1.8));y-=70*h;q=.4*(1-h)-.2;r=.1}
  if(td=='follows'){low(1.6);const h=Math.abs(wob(T,1.1));if(who){px=mix(690,800,p);x=px-440}else x=mix(200,880,p);y-=46*h;q=.3*(.6-h);r=.05*wob(T,1.1)}
  if(td=='hits'&&who){const f=cl((u+.3)/.3);x=mix(x+260,px+190,f*f)+(on?170*out(at(t,e,.5)):0);r=on?.5*out(at(t,e,.5)):-.2*f;q=.8*k;stands=false;px=400}
  if(td=='melts'){flat_=mix(1,.22,io(at(t,e,1)));puddle=io(at(t,e,1))}
  if(td=='hides'){y=by+400*S*(1-.55*g);stands=false}
  if(td=='multiplies')many=on?Math.min(11,Math.floor(u*9)+1):0;
  if(td=='explodes'){boom=u;q=.9*ready;if(on)a=0}
  if(td=='burns')burn=g; if(td=='stinks')stink=1; if(td=='splashes'){splash=u;q=.8*k}
  if(td=='talks')talk=1;
  if(td=='jumps'){if(!who||!more)low(1.35);const h=Math.abs(wob(T,.95));y-=330*h;q=.9*Math.max(0,.3-h)/.3-.35*h;stands=stands&&more}
  if(td=='runs'){low();x=who?mix(600,1000,p):mix(140,960,p);const h=Math.abs(wob(T,2.2));y-=64*h;r=.12;q=.35*(.5-h)}
  if(td=='breaks'&&on)a=0;
  // With arms, a thing can do what a person does.
  if(td=='waves'&&!held){const z=dw*S/2+90;if(who)x=780;hands=[[x-z*.78,y-dh*S*.2,.5,'fist'],[Math.min(990,x+z*.86)+34*wob(T,1.8),y-dh*S*.62-170,-.25,'open']];r=.05*wob(T,.9)}
  if(td=='sits in your chair'&&!held){x=who?750:540;S=Math.min(who?1:1.25,360/dw,400/dh)*(s.size=='small'?.8:1);y=1190;stands=false;behind=()=>armchair(x,FLOOR,who?1:1.1,450,()=>drawThing());hands=[[x-196,y-88,.35,'rest'],[x+196,y-88,-.35,'rest']];if(who)px=215,ps=1.02}
  if(td=='hides behind'&&!held){const v=.5+.5*Math.sin(Math.max(0,u)*2.6-1.57),o=on?1-.55*v:.25;low(2);if(who){px=440;ps=1.2;x=px+mix(60,265,o);S=Math.min(700/dh,520/dw);behind=()=>drawThing();hands=[null,[px+128,FLOOR-560,-.5,'grip']];onto=1}else{x=540+mix(0,300,o);behind=()=>{drawThing();ground(540,FLOOR+6,230);if(more){const m=size(more);thing(more,540,FLOOR,Math.min(1.9,700/m[1],620/m[0]),{T})}else plant(540,FLOOR+10,3.1,T,1)};onto=1}r=.1*o}
  if(td=='climbs on'&&!held){const f=io(cl((u+.25)/.75)),h=Math.sin(f*Math.PI);stands=false;if(more){const m=size(more),z=Math.min(1.5,620/m[1],560/m[0]),X=who?760:540,top=FLOOR-m[1]*z;S=Math.min(S,.85);x=mix(X+330,X,f*f);y=mix(FLOOR,top+18,f)-60*h;behind=()=>{ground(X,FLOOR,m[0]*z*.5);thing(more,X,FLOOR,z,{T,squash:.5*hit(t,e+.5,.4)});drawThing()};if(who)px=230;onto=1}
    else if(who){px=500;ps=1.12;S=Math.min(.78,S,300/dh);const top=FLOOR-822*ps*(s.who=='kid'?.74:1);x=mix(px+330,px+14*wob(T,.8),f*f);y=mix(FLOOR,top+22,f)-50*h;before=true;face.squash=.7*hit(t,e+.48,.5);r=.06*wob(T,.8)}
    else{stands=true;x=mix(960,540,f*f);y=mix(FLOOR,by,f)-70*h}
    q=-.35*h+.7*hit(t,e+.5,.4);if(f<.96){const z=dw*S/2;hands=[[x-z-20,y-dh*S*.75+70*wob(T,2),.4,'grip'],[x+z*.3,y-dh*S-20+70*wob(T,2,3),-.3,'grip']]}}
  if(td=='grabs'&&!held){const f=out(at(t,e-.12,.22)),back_=on?io(cl((u-.18)/.5)):0,X=x-dw*S*.5;if(more){const mx=mix(who?540:300,X-20,back_),my=by-90;hands=[[mix(X-20,mx-30,f),my-30,.2,'grip'],[mix(X+40,mx+66,f),my+50,-.2,'grip',-1]];onto=[mx,by-30*back_]}
    else if(who){px+=70*back_;const hx=px+128*ps,hy=py-410*ps;hands=[[mix(X-20,hx,f),mix(y-160,hy,f),.2,'grip'],[mix(X+60,hx+26,f),mix(y-120,hy+84,f),-.2,'grip',-1]]}else{const z=1+.5*f;hands=[[x-240*z,y-60,.3,'open'],[x+240*z,y-60,-.3,'open']];S*=1+.25*f}
    x+=70*back_*(more?1:.6);r=.12*back_;q=.4*k}
  if((td=='opens the door'||td=='knocks at the door')&&!held){const open=td=='opens the door',P_=1170,X=open?(who?720:540):330;stands=false;y=P_;S=Math.min(S,open?330/dw:1.05,420/dh);x=open?X:810;const f=open?back(cl(u/.45)):0;if(who){px=215;ps=1}
    const n=u>-.1?Math.max(0,Math.cos((u+.02)*TAU*2.2)):.3,z=!open&&u>-.1&&u<1.7?n:0;
    behind=()=>{for(let i=0;i<3;i++)rr((open?X-300:60)-i*34,P_+i*143,(open?600:1000)+i*68,147,8,i%2?'#cfc7dc':'#dcd6e8',9);
      doorway(X,P_,760,{open:f,inside:()=>{if(open&&f>0){c.save();c.globalAlpha=.5;for(let i=0;i<8;i++)G(X,830,1,i/8*TAU+T*.3,()=>poly([[0,0],[600,-70],[600,70]],'#fff',0));c.restore();if(f<.7)drawThing()}},
        peek:()=>{if(!open&&who&&u>.25)G(0,60-40*io((u-.25)/.3),.6,0,()=>head(0,0,1,{...face,look:[1,.1],t:T},LOOKS[who]))}});if(!open||f>=.7)drawThing()};
    hands=open?(f>.7?[[x-dw*S/2-70,y-dh*S*.7,.3,'open'],[X+150,y-dh*S*.55,-.3,'grip']]:null):[[mix(x-dw*S/2-40,X+214,.35+.65*z),P_-430,.2,'fist'],null];prop=()=>{if(!open)knocks(X+214,P_-430,z,-1)};if(who&&!open)before='gone'}
  const focus=close||near||giant?540:who&&d&&!held?560:who?cl(px,440,640):540;
  // the person: arms, feet, lean and where the head is
  const stance=STANCE[s.feels]||STANCE.calm,shake=cam_=='shake'?34:0;let A=stance[0],lean=stance[1],hy=stance[2],hx=0,walk=0,down=0,stuck=0,feet=null,sink=0,under=null,psq=0,front=null,tilt=stance[3]+.03*wob(T,.45),bedded=0,seated=0;
  const look=d&&!face.look?[near?.8:cl((x-px)/420,-1,1),cl((y-200*S-900)/600,-1,1)]:face.look||[.5*wob(T,.25),0];
  const pose=(to,v=g)=>{A=A.map((m,i)=>{const n=to[i];return n?[mix(m[0],n[0],v),mix(m[1],n[1],v),mix(m[2],n[2],v),v>.4?n[3]:m[3]]:m})},goal=(X,Y)=>[(X-px)/ps,(Y-py)/ps];
  if(does!='stands')tilt=hy=lean=0;
  if((does=='walks'||td=='follows'&&who&&!held)&&does!='runs'){walk=1;if(!['chases','follows'].includes(td)&&!['opens the door','sits in your chair'].includes(td))px=mix(px-(d||more?130:260),px+40,out(p));A=[[-60+110*wob(T,2.2),-290,.28,'fist'],[60-110*wob(T,2.2),-290,-.28,'fist']];lean=.04}
  if(td=='chases'&&who&&!held&&does!='runs'){walk=1.4;lean=.14;if(!['panics','cries'].includes(does))A=[[-120,-650+20*wob(T,5),.3,'open'],[170,-650+20*wob(T,5,1),-.3,'open']]}
  if(does=='runs'){walk=1.6;lean=.17;if(!['chases','follows'].includes(td))px=mix(200,d&&!giant?420:880,p);const v=wob(T,2.75);A=[[-40+130*v,-400-40*v,.5,'fist'],[60-130*v,-400+40*v,-.5,'fist']];py-=Math.abs(34*wob(T,2.75))}
  if(does=='jumps'){const h=on?Math.abs(Math.sin(u*4.2))*Math.exp(-u*.6):0;psq=1.1*ready-.45*h+(on&&h<.16&&u>.1?(.16-h)*4*Math.exp(-u*.6):0);py-=h*330;A=[[-150,-260,.2,'fist'],[150,-260,-.2,'fist']];pose([[-200,-700,.15,'open'],[200,-700,-.15,'open']],on?.4+.6*h:-.25*ready);if(h>.1)feet=[[-70,-20-90*h,-.4],[70,-20-40*h,.4]]}
  if(does=='falls'){const f=cl(u/.42),b=on?1.42*(f*f-.12*Math.sin(cl((u-.42)/.25)*Math.PI)):-.1*ready;const m=td=='chases'||td=='follows'?-1:1;lean=-b*m;px=mix(px,m>0?170+640*ps:200,f);py+=70*f;A=[[-210,-560+110*wob(T,on?3:1.4),.2,'open'],[210,-560+110*wob(T,on?3:1.4,2),-.2,'open']];if(on)feet=[[-50,-30-40*f,-.3],[90,-50-90*f,.3]];if(f>=1)Object.assign(face,{eyes:'sq',mouth:'wob'});front=()=>{puff(480,FLOOR+50,u-.4,7);if(f>=1)for(let i=0;i<4;i++)star(px-m*640*ps+Math.cos(T*4+i*1.57)*170,1330+Math.sin(T*4+i*1.57)*44,24,'#ffd83b',T*3)}}
  if(does=='points'){const[X,Y]=d&&!giant?goal(x-dw*S*.5,y-dh*S*.5):[300,-560],v=Math.atan2(Y+450,X-92);lean=.06*g;A=[...STANCE.calm[0]];pose([[-122,-286,.85,'fist'],[92+190*Math.cos(v)+12*k,-450+190*Math.sin(v),0,'point']])}
  if(does=='cheers'){const h=on?Math.abs(wob(T,1.3)):0;py-=70*h;psq=.8*ready+.5*Math.max(0,.25-h);pose([[-200,-720+30*wob(T,2.6),.12,'open'],[200,-720+30*wob(T,2.6,1),-.12,'open']]);if(!['sad','angry','scared'].includes(s.feels))face.mouth='laugh';front=()=>{if(on)for(let i=0;i<18;i++){const v=(u*.55+rnd(i))%1;G(px+(rnd(i+5)-.5)*900,380+v*900,1,T*5+i,()=>rr(-12,-7,24,14,3,['#ffd83b','#ff7ab0','#5cc8ff','#8be08b'][i%4],4))}}}
  if(does=='shakes'){px+=(5+7*g)*wob(T,13);A=[[70,-420,.5,'rest'],[-70,-380,-.5,'rest']];face.mouth='grit';face.sweat=1;sink=14;front=()=>{for(const m of[-1,1])for(let i=0;i<3;i++){const f=()=>{const X=px+m*(205+16*i)*ps,Y=py-(760-i*170)*ps;c.moveTo(X,Y);c.lineTo(X+m*20,Y+30);c.lineTo(X,Y+60);c.lineTo(X+m*20,Y+90)};line(20,f);line(10,f,'#8fe3ff')}}}
  if(does=='cries'){const v=6*wob(T,4);face.cry=1;Object.assign(face,{eyes:'shut',mouth:'wob',brow:-1});A=[[-112,-590+v,.75,'fist'],[112,-590-v,-.75,'fist']];hy=16+v;front=()=>{el(px,py+22,(120+90*p)*ps,26,'#7fd8ff',7)}}
  if(does=='laughs'){const h=Math.abs(wob(T,2.4))*(on?1:.3);Object.assign(face,{eyes:'joy',mouth:'laugh',brow:-.4,cry:0});lean=-.12*g;hy=-14*h;tilt=-.12*g+.05*wob(T,2.4);psq=.35*h;const[X,Y]=d&&!giant?goal(x-dw*S*.5,y-dh*S*.5):[0,0],v=Math.atan2(Y+450,X-92);pose([[-20,-330,.55,'rest'],d&&!giant?[92+180*Math.cos(v),-450+180*Math.sin(v),0,'point']:[30,-300,-.55,'rest']]);front=()=>{for(let i=0;i<4;i++){const m=(T*.55+i/4)%1,z=i%2?1:-1;c.save();c.globalAlpha=Math.min(1,(1-m)*2);big('HA',px+z*(190+70*m)*ps-(z>0&&d?20:0),py-(760+300*m)*ps,58+34*m,'#ffe14a',z*.2,16);c.restore()}for(const z of[-1,1])el(px+z*(118+6*h)*ps,py-(640-20*h)*ps,12,16,'#5cc8ff',6)}}
  if(does=='thinks'){hy=-4;tilt=.07;face.look=[.6,-.9];if(s.feels!='scared')face.mouth='flat';A=[[-20,-400,.5,'rest'],[56,-512+6*wob(T,1),-.75,'fist']]}
  if(does=='looks closely'){lean=.11;hx=16;A=[[-122,-286,.85,'fist'],[172,-520+10*wob(T,.6),-.4,'grip']];front=()=>{const X=px+(118+14*wob(T,.5))*ps,Y=py-650*ps;lens(X,Y,T);el(X,Y,56,60,'#fff',9);el(X+16,Y+4,30,30,INK,0);el(X+8,Y-8,9,9,'#fff',0)};hy=6}
  if(does=='panics'){walk=1.5;A=[[-158,-690+26*wob(T,5),.5,'open'],[158,-690+26*wob(T,5,1),-.5,'open']];px+=34*wob(T,.9);tilt=.12*wob(T,2.4);face.sweat=1}
  if(does=='calls'){A=[...STANCE.calm[0]];pose([[-196,-470+40*wob(T,.9),.3,'open'],[170,-575,-.62,(X,Y)=>G(X+4,Y-34,1,.12,()=>{rr(-32,-110,64,170,18,'#2b2840',9);rr(-20,-92,40,120,8,'#8fe3ff',0)})]],back(at(t,.05,.3)));tilt=.07;if(on&&s.speaker!='thing')face.mouth=Math.abs(wob(T,2.6))>.4?'o':'smile';front=()=>{for(let i=0;i<3;i++){const v=(T*1.1+i/3)%1;c.save();c.globalAlpha=1-v;line(12,()=>c.arc(px+205*ps,py-690*ps,60+100*v,-1.5,-.1),'#ffffff');c.restore()}}}
  if(does=='sleeps'&&!seat)bedded=1,stands=false;
  if(does=='hides'){py+=(s.who=='kid'?0:on?92+150*hit(t,e+.1,.7)*cl(u/.1):0)*ps/1.12;hy=0;A=[[-190,-560,.3,'rest'],[190,-560,-.3,'rest']];down=1}
  if(does=='is stuck'){ps*=.92;py=1510+10*wob(T,1.4);A=[[-150,-430+16*wob(T,1.1),.5],[150,-430+16*wob(T,1.1,1),-.5]];stuck=1}
  if(does=='sits down'&&!seat){const f=io(cl((u+.1)/.3));seated=1;py=FLOOR-mix(120,-14,f);psq=.6*hit(t,e+.2,.4)-.3*(1-f);A=[[-236,-372,.25,'rest'],[236,-372,-.25,'rest']];tilt=.05}
  // together with the thing
  if(does=='pushes'){const v=on?Math.min(1,u/1.5):0,st=.5+.5*wob(T,1.6);face.mouth='grit';face.brow=1;face.sweat=1;if(d){low(1.7);S=Math.max(S,Math.min(560/dh,560/dw));x=(more?760:720)+150*v+(on?8*st:0);r=-.05*g;px=x-dw*S*.5-290}else px=430+130*v;lean=.27;walk=on?.8:0;const z=(x-dw*S*.42-px)/ps;A=d?[[z*.92-120,-520,.15,'open'],[z*.92-116,-400,-.1,'open']]:[[250,-560,.1,'open'],[262,-440,-.1,'open']];front=()=>{if(on)for(let i=0;i<3;i++){const m=(T*1.3+i/3)%1;c.save();c.globalAlpha=1-m;el((d?x-dw*S*.4:px+200)-170*m,FLOOR-10-70*m,20+30*m,18+24*m,'#f4ecdf',5);c.restore()}if(!d)line(14,()=>{c.moveTo(px+330,FLOOR-900);c.lineTo(px+330,FLOOR)},'#ffffff')}}
  if(does=='pulls'){const j=on?Math.max(0,wob(T,1.1)):0;face.mouth='grit';face.brow=1;face.sweat=1;lean=-.3-.06*j;px=(d?330:440)-24*j;if(d){low(1.6);S=Math.max(S,Math.min(520/dh,520/dw));x=mix(860,770,on?cl(u/1.6):0)-14*j;r=-.1-.05*j}feet=[[60,-16,-.25],[150,-16,-.35]];A=[[150,-470,.1,'grip'],[210,-440,-.15,'grip']];const X0=px-60*ps,Y0=py-420*ps,X1=d?x-dw*S*.34:1200,Y1=d?y-dh*S*.45:py-440*ps;front=()=>{line(24,()=>{c.moveTo(X0+130,Y0+70);c.lineTo(X0+200,Y0+34);c.lineTo(X1,Y1)});line(13,()=>{c.moveTo(X0+130,Y0+70);c.lineTo(X0+200,Y0+34);c.lineTo(X1,Y1)},'#e8c48a');if(d)el(X1,Y1,26,34,null,20),line(12,()=>c.ellipse(X1,Y1,26,34,0,0,TAU),'#e8c48a')}}
  if((does=='locks the door'||does=='knocks')&&!['opens the door','knocks at the door'].includes(td)){const lock=does[0]=='l',X=800,DX=X-200,n=u>-.1&&u<1.7?Math.max(0,Math.cos((u+.02)*TAU*2.2)):0;px=300;ps=1.15;behind=null;stands=false;hands=null;before='alone';const kY=985,[hx_,hy_]=goal(lock?DX+4:DX-4-60*(1-n),lock?kY:900);A=[[-122,-286,.85,'fist'],[hx_,hy_,lock?-.1:-.22,lock?'grip':'fist']];lean=lock?.05:.03;
    prop=()=>{doorway(X,FLOOR,1000,{peek:d?()=>thing(d,0,90-(lock?0:150*(1-io((u-.5)/.4)))+8*wob(T,1),Math.min(.52,.52*400/Math.max(dw,dh)),{T,alive:s.alive,feels:s.thing_feels||'calm',look:[-.8,.1],talk}):null,lock:w=>{if(lock){rr(20,kY-74,70,148,16,'#cfd6e4',8);el(55,kY,15,20,INK,0)}else el(48,kY,22,22,'#ffd83b',8)}});
      if(lock){if(u>.25){const v=cl((u-.25)/.25);chain(X-215,1060,X+215,930,v);chain(X-215,930,X+215,1060,v);if(u>.45)padlock(X,990,back(cl((u-.55)/.2)))}G(DX+18,kY,1,on?1.57*io(cl(u/.2)):0,()=>{rr(-8,-10,64,20,6,'#ffd83b',7);el(-34,0,40,32,'#ffd83b',9);el(-34,0,15,12,'#b8860b',5)})}};
    front=()=>{if(lock&&u>.55)for(let i=0;i<6;i++){const v=cl((u-.55)/.4),m=i/6*TAU;if(v<1)star(X+Math.cos(m)*(90+110*v),970+Math.sin(m)*(90+110*v),26*(1-v)+4,'#ffe14a',T)}if(!lock)knocks(DX-14,900,n,-1)}}
  if(does=='gives'&&!held){const v=on?io(cl((u-.1)/.4)):0,X=d&&!giant?x-dw*S*.5-90:px+330,Y=d&&!giant?by-10:py-360*ps,[gx,gy]=goal(mix(px+190*ps,X,v),mix(py-420*ps,Y,v));lean=.1*v;face.mouth='smile';A=[[gx-96,gy+4,.2,'open'],[gx+76,gy+14,-.1,'open']];
    front=()=>{const GX=px+gx*ps,GY=py+gy*ps;if(more)thing(more,GX,GY,.55,{T,squash:.3*k});else giftbox(GX,GY,1.05,.04*wob(T,1));if(on)for(let i=0;i<5;i++)star(GX+Math.cos(T+i*1.26)*150,GY-90+Math.sin(T+i*1.26)*120,14+6*wob(T,2,i),'#ffe14a',T)};if(d&&s.alive&&v>.6)s.thing_feels=s.thing_feels=='angry'?'happy':s.thing_feels}
  if(does=='climbs'){const f=on?io(cl(u/1.6)):0,v=wob(T,1.3);px=d?320:540;if(d&&!giant){stands=false;x=800;S=Math.min(S,.95);y=700;prop=()=>{rr(560,696,640,40,10,'#c98a4a',10);for(const X of[640,1010])poly([[X,736],[X+40,736],[X,830]],'#8a5a3c',8)}}const top=py-mix(20,360,f),LX=px;behind=(b=>()=>{if(b)b();for(const m of[-1,1])rr(LX+m*150-18,330,36,1330,10,'#c98a4a',10);for(let i=0;i<9;i++)rr(LX-140,420+i*136,280,30,8,'#e8b67a',8)})(behind);py=top;feet=[[-64,-40-70*Math.max(0,v),0],[64,-40-70*Math.max(0,-v),0]];A=[[-122,-690+90*v,.25,'grip'],[122,-690-90*v,-.25,'grip']];tilt=.05*v;face.look=face.look||(d?[.8,-.4]:[0,-1])}
  if(does=='digs'){const v=(T*.9)%1,z=v<.5?io(v*2):1-io(v*2-1),GX=px+250;py-=0;lean=.12+.12*z;A=[[60+30*z,-470+90*z,.35,'grip'],[190+20*z,-330+100*z,-.2,'grip']];const M=lean;prop=()=>{};front=()=>{const X1=px+(60+30*z+60)*ps,Y1=py-(470-90*z)*ps,X2=GX+80,Y2=FLOOR-60+90*z;el(GX+90,FLOOR+20,190,40,'#4a2f24',9);line(34,()=>{c.moveTo(X1-20,Y1-60);c.lineTo(X2,Y2-100)});line(20,()=>{c.moveTo(X1-20,Y1-60);c.lineTo(X2,Y2-100)},'#c98a4a');G(X2,Y2-100,1,-.35,()=>P('#aab4c8',10,()=>{c.moveTo(-58,0);c.lineTo(58,0);c.quadraticCurveTo(62,90,0,146);c.quadraticCurveTo(-62,90,-58,0)}));
      P('#7a4f38',10,()=>{c.moveTo(GX-90,FLOOR+90);c.quadraticCurveTo(GX+20,FLOOR+30,GX+90,FLOOR+44);c.quadraticCurveTo(GX+190,FLOOR+30,GX+290,FLOOR+90);c.closePath()});P('#7a4f38',10,()=>{const h=60+110*p;c.moveTo(px-300,FLOOR+60);c.quadraticCurveTo(px-190,FLOOR-h*1.6,px-60,FLOOR+60);c.closePath()});
      for(let i=0;i<7;i++){const m=(T*.9+.5-rnd(i)*.12)%1;if(m<.7)el(GX+80-m*760-rnd(i+3)*60,FLOOR-120-1300*m*(1-m*1.15)-rnd(i+6)*90,16+12*rnd(i),14+10*rnd(i+1),'#8a5a3c',6)}};if(d&&!giant)x=Math.max(x,860),S=Math.min(S,.9)}
  let hold=null;
  if(held&&(does=='holds'||does=='gives')){px=410;const z=does=='gives'?30*g:0;A=[[178+z,-396,.28,'open'],[300+z,-410,-.2,'open']];under=[];hold=[235+z,-405+8*wob(T,.8),Math.min(.95,SIZE[s.size]||.8)];tilt=.06;hx=-14;if(does=='gives'){face.mouth='smile';lean=.05}}
  if(held&&does=='hugs'){const v=.5+.5*wob(T,1.2);px=480;A=[[150,-400+14*v,.4,'rest'],[206,-330+14*v,-.75,'rest']];hold=[118,-292,.95];lean=.05*wob(T,.6);tilt=.16;hx=-34;face.eyes=face.eyes=='wide'?'wide':'joy'}
  if(held&&does=='eats'){const b=.5+.5*wob(T,1.4);px=470;A=[[-122,-286,.85,'fist'],[196-54*b,-470-60*b,-.35,'grip']];hold=[196-54*b,-478-60*b,.62];face.mouth=b>.55?'laugh':'puff';if(b<=.55)face.puff=.8;front=()=>{for(let i=0;i<6;i++){const v=(T*1.4+i/6)%1;el(px+(40+90*v*(rnd(i)-.3)*2)*ps,py-(540-260*v*v)*ps,8,7,'#e8b67a',4)}}}
  if(held&&does=='throws'){const f=on?u:0;px=on?430+30*out(u/.3):430-30*ready;lean=on?.2*(1-cl((u-.4)/.5)):-.16*cl((u+.5)/.4);A=[[on?-170:190,on?-300:-540,on?.3:-.1,'open'],on?[270,-430,-.1,'open']:[40,-800,.35,'open']];hold=on?null:[-20,-790,.6];if(on){x=px+240+f*1500;y=960-f*700+f*f*900;r=f*9;S=.7;q=-.4}}
  if(td=='hits'&&who&&on){lean=-.34*out(at(t,e,.3));px-=90*out(at(t,e,.3));Object.assign(face,{eyes:'sq',mouth:'scream'});A=[[-210,-560,.2,'open'],[210,-600,-.2,'open']]}
  if(td=='grabs'&&!held&&who&&!more){lean=.16*(on?1:0);if(on)A=[[-190,-640+60*wob(T,3),.3,'open'],[goal(hands[0][0],0)[0],-410,-.1,'fist']]}
  if(td=='follows'&&who){face.look=[-1,.1];tilt=-.08}
  if(before==true&&does=='stands'){face.look=[.1,-1];A=[[-190,-610+20*wob(T,2),.3,'open'],[190,-610+20*wob(T,2,1),-.3,'open']];hy=6}
  // the camera
  const fx=focus,fy=close?760:900;
  const z={'push in':mix(1,1.12,io(p)),'zoom in':mix(1,1.42,io(at(t,e,.35))),'zoom out':mix(who&&d&&!held?1.22:1.5,1,out(at(t,e-.2,.6))),still:1.04+.02*wob(T,.1)}[cam_]||mix(1,1.1,io(p));
  cam(mix(540,fx,.5),mix(800,fy,z>1.2?.5:0),wide||more?1+(z-1)*.45:z,shake*(.25+k)+({explodes:60,falls:22,hits:46,breaks:40}[td]||0)*k+({falls:34,jumps:14}[does]||0)*k,T);
  // Behind the actors everything has a softer line, and light air in front of it.
  PEN=s.night?'#120f2c':'#6b5470';DARK=s.night&&s.place!='space'&&s.place!='nowhere'&&s.place!='sea'?1:0;(PLACES[s.place]||PLACES.nowhere)(T,s.night,k);c.globalAlpha=1;PEN=INK;DARK=0;
  c.fillStyle=s.night?'rgba(30,24,80,.10)':'rgba(255,250,235,.16)';c.fillRect(-300,-300,1700,2500);
  if(near){face.look=look;bigFace(540,740,2.35+.2*io(at(t,e,.4)),s.who,face,T);if(d)thing(d,925,1050,.62,{T,alive:s.alive,feels:s.alive?'calm':'',r:.08*wob(T,.7),squash:.6*k,talk})}
  else{
    const shown=before!='alone';
    if(prop)prop();if(bedded)bed();
    if(who&&giant)drawThing();
    if(behind)behind();
    if(who&&!close&&before!='gone'&&!bedded)person_();
    if(more&&td!='swallows'&&!onto&&!['gives','pushes','pulls'].includes(does)){ // The second thing stands beside the first, not under the words.
      if(giant)G(0,0,1,0,()=>{ground(830,FLOOR+40,130);thing(more,830,FLOOR+40,.8,{T,squash:.4*k})});
      else if(!seat){const X=who?hold||held?870:548:290,Y=floats?by+20*wob(T,.4,1):by;if(!COUNTER[s.place]&&!floats&&stands===false&&!bedded)stand(X,Y,280);else if(stands)stand(X,Y,who?240:300);thing(more,X,Y,who?.6:.9,{T,squash:.4*k,r:.03*wob(T,.7)})}
      else thing(more,560,1340,.45,{T,squash:.4*k})}
    if(d&&!(who&&giant)&&!hold&&!behind&&shown){if(stands){const tw=Math.max(300,Math.min(close?760:560,dw*S+70));stand(x,by,more&&who?Math.min(tw,360):tw)}else if(!floats&&!COUNTER[s.place]&&!close&&!giant&&!bedded&&td!='flies in'&&td!='hits'&&!held)ground(x,FLOOR+6,dw*S*.42*(1-cl((FLOOR-y)/1300)));drawThing()}
    
    if(more&&!onto&&(does=='pushes'||does=='pulls'))thing(more,x,y-dh*S*.96,.6,{T,r:.05*wob(T,2)}); // riding on top
    if(does=='climbs'&&behind&&d&&!giant)drawThing();
    if(Array.isArray(onto))thing(more,onto[0]+40,onto[1],.6,{T});
    if(hands&&!hold&&a>0&&shown)rubber(d,x,y,S,hands);
    if(more&&td=='swallows'){const f=cl((u+.1)/.45),g_=f*f*(3-2*f);if(f<1)thing(more,mix(who?430:200,x,g_),mix(1500,y-190*S,g_)-260*Math.sin(Math.PI*g_),.62*(1-.8*g_),{T,r:5*g_})}
    if(front)front();if(prop&&before=='gone')prop();
    if(!close&&FRONT[s.place]&&!['locks the door','knocks','climbs','digs','pushes','pulls'].includes(does))FRONT[s.place](T,s.night,k);
    if(td=='hides'&&!close&&!held){const tw=Math.max(320,420*S);rr(x-tw/2,by+20,tw,520,16,'#a8653a');for(let i=0;i<3;i++)rr(x-tw/2+20+i*(tw-40)/3,by+50,(tw-40)/3-10,470,12,'#b87a48',7);rr(x-tw/2-20,by-6,tw+40,48,16,'#c98a4a')}
    if(stuck){const L=px-250,R=px+250,B=1080;P('#d9a066',14,()=>{c.moveTo(L,B);c.lineTo(R,B);c.lineTo(R-46,B+500);c.lineTo(L+46,B+500);c.closePath()});inside(()=>{c.moveTo(L,B);c.lineTo(R,B);c.lineTo(R-46,B+500);c.lineTo(L+46,B+500);c.closePath()},()=>{for(let j=0;j<6;j++)for(let i=0;i<8;i++)rr(L+10+i*66+(j%2)*33,B+62+j*76,48,42,14,j%2?'#a8653a':'#b87a48',7)});rr(L-26,B-34,R-L+52,64,30,'#e8b67a',14);for(const m of[-1,1])G(px+m*150,B-8,1.25,1.57,()=>hand(0,0,0,'grip',m,(LOOKS[s.who]||{}).skin||SKIN))}
    if(down){const B=1040;ground(px,FLOOR+20,330);rr(px-300,B,600,580,30,'#8a5a3c');for(let i=0;i<4;i++)rr(px-276+i*140,B+30,124,530,16,'#a8703f',7);rr(px-320,B-22,640,54,16,'#c98a4a',11);if(on)for(const m of[-1,1])G(px+m*190,B-6,1.2,1.57,()=>hand(0,0,0,'grip',m,(LOOKS[s.who]||{}).skin||SKIN))}}
  function person_(){const f={...face,look:does=='points'&&giant?[0,0]:look,tilt,t:T,...(face.look?{look:face.look}:{})};if(s.speaker==s.who&&s.who!='narrator')f.mouth=Math.abs(wob(T,3.1))>.45?'o':'smile';
    if(does=='sleeps')Object.assign(f,{eyes:on&&s.feels=='scared'?'wide':'shut',mouth:'o',tilt:.2});
    const draw=()=>{if(!floats&&!seated&&!down&&!stuck&&!seat&&does!='climbs')ground(px,FLOOR+8,(does=='falls'&&on?330:150)*ps*(1-cl((FLOOR-py)/900)));people(s.who,px,py,ps,{t:T,walk,lean,arms:A,feet,sit:seated,sink,under,squash:psq,hx,hy,face:f})};
    if(seated)armchair(px,FLOOR,1.22,290,draw);else if(down)inside(()=>c.rect(-300,-300,1700,1700),draw);else draw();
    if(hold&&does=='hugs')for(let i=0;i<5;i++){const v=(T*.45+i/5)%1;G(px+(i%2?1:-1)*(190+60*i%170)*ps,py-(420+620*v)*ps,(1-v*.6)*1.5,.2*wob(T,.7,i),()=>P('#ff5a7a',8,()=>{c.moveTo(0,34);c.bezierCurveTo(-70,-14,-34,-60,0,-24);c.bezierCurveTo(34,-60,70,-14,0,34)}))}
    if(hold){thing(d,px+hold[0]*ps,py+hold[1]*ps,hold[2],{T,alive:s.alive,feels:s.alive?s.thing_feels||'calm':'',r:.06*wob(T,.8),squash:k*.7,talk});const K=s.who=='kid'?.74:1;for(const i of does=='eats'?[1]:[0,1]){if(i&&does=='hugs')continue;const h=A[i];G(px,py,ps*K,lean,()=>hand(h[0],h[1],does=='holds'||does=='gives'?-1.2:does=='hugs'?.3:-.9,h[3],i?-1:1,(LOOKS[s.who]||{}).skin||SKIN))}}
    const hy_=py-640*ps*(s.who=='kid'?.74:1);if(f.cry)for(const m of[-1,1])for(let i=0;i<5;i++){const v=(T*1.1+i/5)%1;el(px+m*(70+150*v)*ps,hy_+(20-60*v+v*v*620)*ps,16*ps,21*ps,'#5cc8ff',6)}
    if(does=='sleeps')zzz(px+130,hy_-90,T);if(does=='runs'||td=='chases')speed(t);if(does=='thinks'){const X=px+(d&&!giant?150:220),Y=hy_-310;for(const[a_,b,m]of[[-100,176,16],[-66,128,24]])el(X+a_,Y+b,m,m*.9,'#ffffff',8);G(X,Y,1+.03*wob(T,.8),0,()=>{cloud(0,0,1.45);if(more)thing(more,0,86,.4,{T});else big('?',0,10,140,'#7d5bd6',.1*wob(T,1),0)})}}
  // Asleep: the head on the pillow, and the thing at the other end of the bed.
  function bed(){const Y=1110,br=8*wob(T,.35),L=LOOKS[s.who]||LOOKS.you;ground(540,FLOOR+10,560);for(const X of[40,980])rr(X,Y+100,60,FLOOR-Y-100,8,'#7a4a34');rr(10,770,96,700,30,'#8a5a3c',11);rr(30,1180,1020,210,20,'#a8703f',11);rr(70,Y-20,970,190,50,'#ffffff',10);G(250,Y-70,1,-.08,()=>rr(-170,-60,350,150,64,'#eaf2ff',10));
    G(278,Y-128,.98,-.2+.02*wob(T,.35),()=>head(0,0,1,{...face,eyes:on&&(s.feels=='scared'||s.feels=='surprised')?'wide':'shut',mouth:on&&s.feels=='scared'?'scream':'o',brow:null,sweat:0,t:T},L));
    P('#4a7be0',11,()=>{c.moveTo(396,Y+130);c.quadraticCurveTo(390,Y-60-br,560,Y-66-br);c.quadraticCurveTo(700,Y-80-br,820,Y-30);c.quadraticCurveTo(1030,Y-26,1060,Y+60);c.lineTo(1060,Y+260);c.quadraticCurveTo(720,Y+292,396,Y+250);c.closePath()});P('#bcd8ff',9,()=>{c.moveTo(396,Y+130);c.quadraticCurveTo(390,Y-60-br,500,Y-66-br);c.quadraticCurveTo(470,Y+60,486,Y+262);c.lineTo(396,Y+250);c.closePath()});for(let i=0;i<5;i++)star(600+i*96,Y+70+(i%2)*90,26,'#7fa8ff',.2*i);limb(420,Y+20,580,Y+24-br,-.2,44,L.top);hand(590,Y+24-br,0,'rest',1,L.skin||SKIN);if(!(on&&s.feels=='scared'))zzz(330,Y-330,T)}
  function drawThing(){const o={T,gulp,alive:s.alive,feels:s.thing_feels||'calm',talk,r,squash:q,flat:flat_,...(td=='sits in your chair'||td=='hides behind'?{look:[-.9,.1]}:{})};
    if(stink)smoke(x,y-300*S,T,7,'#8fbf3a',.9);if(puddle)el(x,by,260*S*puddle,34*puddle,d.pic?d.tone:d[0].color);
    if(boom>=0){if(boom<.9){ball(x,y-190*S,(120+330*out(boom/.5))*S*.75,T);}smoke(x,y-100,T,8,'#4a4458',1.4)}
    if(td=='breaks'&&on)d.forEach((h,i)=>{const v=rnd(i)*TAU,o2={...h};G(x+Math.cos(v)*u*620,y-180*S+Math.sin(v)*u*500+u*u*900,S*.9,u*6*(i%2?1:-1),()=>shape({...o2,x:0,y:0}))});
    if(does=='throws'&&on&&held)for(let i=1;i<4;i++)line(16-i*3,()=>{c.moveTo(x-i*90,y-120+i*34);c.lineTo(x-i*90-90,y-120+i*34+40)},'#ffffff');
    if(a>0){thing(d,x,y,S,o);for(let i=0;i<many;i++){const[mx,my]=[[960,560],[700,600],[130,420],[420,380],[960,240],[700,300],[130,180],[420,150],[960,1560],[660,1560],[110,1560]][i];thing(d,mx,my+20*wob(T,.8,i),.5*back(cl(u*9-i)),{...o,r:.12*wob(T,.9,i)})}}
    if(burn){fire(x,y-20,330*S*burn,460*S*burn,T);glow(x,y-200,600,'rgba(255,150,40,.4)')}
    if(splash>=0&&splash<1.6)drops(x,y-200*S,splash,22,900,{g:1500});if(td=='hits'&&k>.1)for(let i=0;i<6;i++){const v=i/6*TAU;star(px+150+Math.cos(v)*220*(1.2-k),900+Math.sin(v)*220*(1.2-k),40*k+8,'#ffd83b',T)}
    if(td=='glows'&&on){c.save();c.globalCompositeOperation='screen';glow(x,y-190*S,520*S*g,'rgba(255,240,150,.85)');c.restore()}if(td=='falls')puff(x,by,u)}
  c.setTransform(1,0,0,1,0,0);if(boom>=0&&boom<.12)flash(.7*(1-boom/.12));
  if(s.shout){const n=s.shout.length;c.save();big(s.shout,540,270,Math.min(210,1500/Math.max(4,n))*back(at(t,e,.25))*(1+.02*wob(T,3)),'#ffe100',-.05+.015*wob(T,2),30);c.restore()}
  flat();vig(s.night?.4:.22)}}
function bigFace(x,y,s,who,f,T){const q=LOOKS[who]||LOOKS.you;G(x,y,s,.03*wob(T,.6),()=>{rr(-46,110,92,90,20,f.skin||q.skin||SKIN,7);G(0,640+4*wob(T,.5),1,0,()=>{P(q.top,9,()=>{c.moveTo(-90,-470);c.quadraticCurveTo(0,-425,90,-470);c.quadraticCurveTo(210,-450,230,-120);c.lineTo(-230,-120);c.quadraticCurveTo(-210,-450,-90,-470)});inside(()=>c.rect(-128,-540,256,420),()=>CLOTHES[q.wear]&&CLOTHES[q.wear](q,24))});head(0,0,1,{...f,t:T},q);if(f.cry)for(const g of[-1,1])for(let i=0;i<3;i++){const v=(T*.9+i/3)%1;el(g*(62+30*v),40+v*150,12,16,'#5cc8ff',5)}})}

const PICTURES={};
function goodbye(s,t,T,p){cam(540,800,1+.06*io(p),0,T);PLACES.nowhere(T,0,0);guy(540,1760,1.15,{t:T,arms:[[-190,-700+30*wob(T,2),.1,'open'],[190,-700+30*wob(T,2,1),-.1,'open']],face:{...FEEL.happy,t:T}});
  const g=back(cl(t/.3)),pic=PICTURES[s.picture];G(540,350,g,0,()=>{if(pic){el(0,0,190,190,'#fff',14);c.save();c.beginPath();c.arc(0,0,180,0,TAU);c.clip();c.drawImage(pic,-180,-180,360,360);c.restore()}else star(0,0,170,'#ffd83b',T)});
  big(s.end,540,640,Math.min(110,1500/Math.max(5,s.end.length))*g,'#fff');const b=1+.05*wob(T,1.5)-.12*hit(t,.7,.3);if(s.end!='SUBSCRIBE')G(540,790,b,0,()=>{rr(-270,-62,540,124,62,'#e8432e',12);big('SUBSCRIBE',0,4,72,'#fff')});vig(.2)}
// ---- a sheet from the sketchbook, for looking at it ----
function sheet(d,alive){flat();c.fillStyle='#ffffff';c.fillRect(0,0,W,H);thing(d,540,1300,2.1,{T:0,alive,feels:'calm'})}
window.open_=async job=>{SHOTS.length=0;for(const d of Object.values(job.book||{}))if(d.art)await outline_art(d);for(const s of job.shots)if(s.picture){const i=new Image();i.src=s.picture;await i.decode();PICTURES[s.picture]=i}job.shots.forEach((s,i)=>{s.number=i;SHOTS.push(play(s,job.book))});start(job.timeline)};
