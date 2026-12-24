// Rooms and bodies for the videos about you, your bed and your body.
function room(T,o={}){const d=o.day;c.fillStyle=d?'#ffd9a8':'#232055';c.fillRect(-1500,-1200,4200,2700);
  c.fillStyle=d?'#ffcf94':'#2a2766';for(let i=-8;i<18;i++)c.fillRect(i*170,-1200,70,2700);
  rr(-1500,1380,4200,1400,0,d?'#b9713f':'#3a2a52');c.fillStyle=d?'#a86234':'#33254a';for(let i=0;i<5;i++)c.fillRect(-1500,1480+i*130,4200,8);
  rr(90,120,330,430,12,d?'#8fdcff':'#0f0d33',14);if(!d){el(320,240,46,46,'#fff3c4',0);for(let i=0;i<9;i++)el(120+rnd(i)*280,150+rnd(i+20)*360,3+2*wob(T,.8,i),3,'#fff',0)}else{el(330,230,52,52,'#ffe14a',0);el(190,430,90,34,'#fff',0)}
  P(null,12,()=>{c.moveTo(255,120);c.lineTo(255,550);c.moveTo(90,335);c.lineTo(420,335)});
  for(const[x,s]of[[40,1],[470,-1]])P(d?'#ff7d6b':'#5b3b8c',9,()=>{c.moveTo(x-s*70,80);c.lineTo(x+s*60,80);c.quadraticCurveTo(x+s*70+8*wob(T,.4,x),360,x+s*10,620);c.lineTo(x-s*70,620);c.closePath()})}
function lamp(x,y,on){G(x,y,1,0,()=>{rr(-90,40,180,250,14,'#7a4a34');el(0,150,9,9,'#fff',5);rr(-9,-60,18,100,6,'#cfd6e4',7);if(on)glow(0,-90,620,'rgba(255,214,120,.75)');poly([[-46,-150],[46,-150],[80,-40],[-80,-40]],on?'#ffe08a':'#6d6496')})}
function coat(x,y,s,mon,T=0){G(x,y,s,mon?.02*wob(T,.4):0,()=>{const k=mon?'#0b0818':'#a86a3a',k2=mon?'#0b0818':'#8a5228',l=mon?0:9;
  if(!mon){rr(-9,-660,18,650,6,'#6b4a34',7);limb(0,-20,-90,0,0,14,'#6b4a34');limb(0,-20,90,0,0,14,'#6b4a34')}
  P(k,l,()=>{c.moveTo(-70,-560);c.quadraticCurveTo(0,-600,70,-560);c.quadraticCurveTo(150,-520,160,-180);c.lineTo(110,-170);c.lineTo(130,-70+(mon?60:0));c.lineTo(-130,-70+(mon?60:0));c.lineTo(-110,-170);c.lineTo(-160,-180);c.quadraticCurveTo(-150,-520,-70,-560)});
  if(!mon){P(null,8,()=>{c.moveTo(0,-560);c.lineTo(0,-74);c.moveTo(-60,-560);c.lineTo(0,-440);c.lineTo(60,-560)});for(let i=0;i<3;i++)el(26,-390+i*90,9,9,'#ffd257',5)}else el(0,-620,66,74,k,0);
  P(k2,l,()=>{c.ellipse(0,-672,136,24,0,0,TAU)});P(k2,l,()=>{c.moveTo(-72,-680);c.quadraticCurveTo(-66,-790,0,-776);c.quadraticCurveTo(66,-790,72,-680);c.closePath()});
  if(mon){const b=(T%3.1)<.12?.1:1;glow(-28,-620,60,'#ff2b2b',.8);glow(28,-620,60,'#ff2b2b',.8);el(-28,-620,13,15*b,'#ffef9a',0);el(28,-620,13,15*b,'#ffef9a',0)}})}
// bed seen from above: head at (540,620)
function bed(T,f,o={}){c.fillStyle='#2b2450';c.fillRect(-1200,-900,3500,3800);for(let i=0;i<14;i++){c.fillStyle='#332b5c';c.fillRect(-1200,-900+i*260,3500,120)}
  rr(40,120,1000,2300,60,'#8a5a3c',12);rr(90,190,900,2300,50,'#dfe6ff',9);rr(190,360,700,430,110,'#fff',9);P(null,6,()=>{c.moveTo(250,440);c.quadraticCurveTo(300,470,290,520);c.moveTo(830,440);c.quadraticCurveTo(780,470,790,520)});
  head(540,620,1,{t:T,neat:0,...f});const by=6*wob(T,.35);
  const y=(o.y||780)+by;P(o.col||'#ff8a5c',10,()=>{c.moveTo(60,y+40);c.quadraticCurveTo(300,y-20,540,y+14);c.quadraticCurveTo(780,y-20,1020,y+40);c.lineTo(1020,2500);c.lineTo(60,2500);c.closePath()});
  P('#ffd9c4',9,()=>{c.moveTo(60,y+40);c.quadraticCurveTo(300,y-20,540,y+14);c.quadraticCurveTo(780,y-20,1020,y+40);c.lineTo(1020,y+130);c.quadraticCurveTo(780,y+70,540,y+104);c.quadraticCurveTo(300,y+70,60,y+130);c.closePath()});
  for(let i=0;i<16;i++){const px=150+(i%4)*250+(i>>2&1)*80,py=y+260+(i>>2)*230;P('#ffb08f',0,()=>{for(let j=0;j<10;j++){const a=j/10*TAU-1.57,r=j%2?16:36;c.lineTo(px+Math.cos(a)*r,py+Math.sin(a)*r)}})}
  if(!o.noplush)plush(210,y+20,1.15,T)}
// bed from the side, person lying, head left
function bedside(T,f={},o={}){rr(60,1190,60,260,10,'#7a4a34');rr(1010,1190,60,260,10,'#7a4a34');rr(20,880,70,460,20,'#8a5a3c');rr(80,1140,960,150,30,'#dfe6ff');rr(100,1040,310,130,60,'#fff');
  G(o.hx||270,o.hy||1000,.86,o.rot??-.25,()=>head(0,0,1,{t:T,...f}));if(o.up)return;P(o.col||'#ff8a5c',10,()=>{c.moveTo(330,1190);c.quadraticCurveTo(340,1030-8*wob(T,.35),520,1040);c.quadraticCurveTo(760,1010+(o.lump||0),900,1060);c.quadraticCurveTo(1040,1050,1056,1190);c.lineTo(1050,1320);c.quadraticCurveTo(700,1350,330,1310);c.closePath()})}
function brain(x,y,s,T,o={}){G(x,y,s,o.r||0,()=>{const k=o.col||'#ff9fc0';if(o.arms){limb(-120,20,o.arms[0][0],o.arms[0][1],.15,24,k);limb(120,20,o.arms[1][0],o.arms[1][1],-.15,24,k)}if(o.legs){const w=o.legs===2?wob(T,2.4)*50:0;limb(-50,100,-60+w,210,0,24,k);limb(50,100,60-w,210,0,24,k)}
  P(k,10,()=>{for(let i=0;i<=11;i++){const a=i/11*TAU,b=(i-.5)/11*TAU,q=1+.03*wob(T,1.4,i);i?c.quadraticCurveTo(Math.cos(b)*196*q,Math.sin(b)*156*q,Math.cos(a)*158,Math.sin(a)*122):c.moveTo(158,0)}});
  P(null,7,()=>{c.moveTo(0,-128);c.quadraticCurveTo(-14,-90,4,-62);c.moveTo(-104,-62);c.quadraticCurveTo(-60,-96,-50,-54);c.moveTo(104,-62);c.quadraticCurveTo(60,-96,50,-54);c.moveTo(-138,34);c.quadraticCurveTo(-104,24,-108,64);c.moveTo(138,34);c.quadraticCurveTo(104,24,108,64)});
  const L=o.look||[0,0];for(const d of[-1,1]){if(o.sleep)P(null,8,()=>c.arc(d*46,0,22,.3,2.84));else{el(d*46,-4,30,o.wide?38:30,'#fff',7);el(d*46+L[0]*12,-4+L[1]*12,o.wide?9:13,o.wide?9:13,INK,0)}if(o.brow!=null)P(null,9,()=>{c.moveTo(d*24,-54+o.brow*12);c.lineTo(d*70,-54-o.brow*12)})}
  if(o.m=='scream')el(0,62,24,28+5*wob(T,8),'#6b1226',7);else if(o.m=='smile')P(null,8,()=>c.arc(0,46,24,.2,2.94));else if(o.m=='o')el(0,60,12,14,'#6b1226',6);else P(null,8,()=>{c.moveTo(-20,60);c.lineTo(20,60)})})}
// see-through body: outline standing, insides drawn by f (clipped)
const bodyPath=()=>{c.moveTo(-60,-890);c.bezierCurveTo(-190,-900,-190,-1170,0,-1170);c.bezierCurveTo(190,-1170,190,-900,60,-890);c.lineTo(62,-850);c.quadraticCurveTo(210,-840,214,-740);c.lineTo(236,-420);c.quadraticCurveTo(200,-380,168,-420);c.lineTo(140,-690);c.lineTo(140,-440);c.lineTo(136,-20);c.quadraticCurveTo(80,20,22,-20);c.lineTo(6,-390);c.lineTo(-6,-390);c.lineTo(-22,-20);c.quadraticCurveTo(-80,20,-136,-20);c.lineTo(-140,-440);c.lineTo(-140,-690);c.lineTo(-168,-420);c.quadraticCurveTo(-200,-380,-236,-420);c.lineTo(-214,-740);c.quadraticCurveTo(-210,-840,-62,-850);c.closePath()};
function xray(x,y,s,f){G(x,y,s,0,()=>{c.save();c.beginPath();bodyPath();c.fillStyle='#20407a';c.fill();c.clip();f&&f();c.restore();P(null,13,bodyPath);c.lineWidth=5;c.strokeStyle='#8fd0ff';c.stroke()})}
const bg=(a,b)=>{c.save();c.setTransform(1,0,0,1,0,0);c.fillStyle=grad(0,0,0,H,a,b);c.fillRect(0,0,W,H);c.restore()};
const flat=()=>c.setTransform(1,0,0,1,0,0);
function zzz(x,y,T){for(let i=0;i<3;i++){const k=(T*.5+i/3)%1;c.save();c.globalAlpha=1-k;big('Z',x+k*120+20*wob(T,.6,i),y-k*260,50+60*k,'#bfe4ff',.15,14);c.restore()}}
function cloud(x,y,s,col='#fff'){for(const[a,b,r]of[[-90,10,60],[-30,-30,80],[50,-20,70],[110,14,50]])el(x+a*s,y+b*s,r*s,r*s*.85,col,8);el(x,y+20*s,130*s,42*s,col,0)}
function star(x,y,r,col,a=0){P(col,7,()=>{for(let j=0;j<10;j++){const q=j/10*TAU-1.57+a,z=j%2?r*.45:r;c.lineTo(x+Math.cos(q)*z,y+Math.sin(q)*z)}c.closePath()})}
function flash(a,col='255,255,255'){flat();c.fillStyle=`rgba(${col},${a})`;c.fillRect(0,0,W,H)}

// a different main character: colours, hair and something on the head. const [man,face]=person({...})
const person=o=>{const sw=(s,m)=>{for(const[k,v]of Object.entries(m))s=s.replaceAll(new RegExp('\\b'+k+'\\b','g'),"'"+v+"'");return s};const H=eval('('+sw(head.toString(),{HAIR:o.hair,SKIN:o.skin||SKIN})+')');const hd=(x,y,s,f={})=>{H(x,y,s,f);if(o.hat)G(x,y,s,f.tilt||0,()=>o.hat(f))};return[eval('(function(head){return '+sw(guy.toString(),{HOOD2:o.top2,HOOD:o.top,JEANS:o.legs,SKIN:o.hands||o.skin||SKIN})+'})')(hd),hd]};
