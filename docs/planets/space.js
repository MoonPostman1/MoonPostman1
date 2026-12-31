// The stars are projected in depth. Each orbital gate occupies a fixed plane
// along the flight path, so every opening leads into the following one.
const TAU = Math.PI * 2;
const clamp = x => Math.max(0, Math.min(1, x));
const mix = (a, b, t) => a + (b - a) * t;
function smooth(a,b,t) {
  const s = clamp((t-a)/(b-a));
  return s*s*(3-2*s);
}

function halo(ctx,x,y,r,rgb,alpha) {
  const gradient = ctx.createRadialGradient(x,y,0,x,y,r);
  gradient.addColorStop(0,'rgba('+rgb+','+alpha+')');
  gradient.addColorStop(.18,'rgba('+rgb+','+alpha*.38+')');
  gradient.addColorStop(1,'rgba('+rgb+',0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(x-r,y-r,2*r,2*r);
}

function spark(ctx,x,y,r) {
  halo(ctx,x,y,10*r,'134,191,255',.72);
  ctx.fillStyle='#f1faff';
  ctx.beginPath();
  for (let i=0;i<8;i++){
    const size = i%2 ? .57*r : 4*r;
    ctx.lineTo(x+Math.cos(i*TAU/8)*size,y+Math.sin(i*TAU/8)*size);
  }
  ctx.fill();
}

function gate(c, r, index, turn) {
  if (r < 5 || r > Math.hypot(c.canvas.width, c.canvas.height)) return;
  c.save();
  c.rotate(turn+index*.87);
  const color = index%2 ? '251,168,211' : '128,233,249';
  const tint = a => 'rgba('+color+','+a+')';
  function arc(size, width, stroke, from=0, to=TAU) {
    c.strokeStyle = stroke;
    c.lineWidth = width;
    c.beginPath();
    c.arc(0,0,r*size,from,to);
    c.stroke();
  }
  // A recessed inner rim, a back-lit edge and twelve individually lit sectors.
  arc(1.008,r*.05,'#11192b');
  arc(1.02,r*.032,'#233049');
  arc(.975, Math.max(.6,r*.004), tint(.9));
  arc(1.08,1,tint(.43));
  arc(.924,.75,tint(.45));
  arc(.747,.5,tint(.25));
  for (let i=0;i<12;i++) {
    const a=i*TAU/12;
    arc(1.02,r*.024,'#41516c',a+.01,a+.45);
    arc(1.02,r*.021,'#121c30',a+.025,a+.445);
    arc(1.01,Math.max(.9,r*.005),tint(i%3?.58:.92),a+.04,a+.35);
    arc(1.057,r*.009,tint(.63),a+.01,a+.09);
    if (i%3===1) {
      arc(.938,r*.01,tint(.9),a+.05,a+.31);
      halo(c,r*Math.cos(a),r*Math.sin(a),r*.25,color,.52);
      spark(c,.99*r*Math.cos(a),.99*r*Math.sin(a),Math.max(1.2,r*.007));
    }
  }
  if(r>65) {
    c.beginPath();
    for(let i=0;i<168;i++) {
      const a=i*TAU/168, d=(i%7 ? 1.107 : 1.142)*r;
      c.moveTo(r*1.085*Math.cos(a),r*1.085*Math.sin(a));
      c.lineTo(d*Math.cos(a),d*Math.sin(a));
    }
    c.lineWidth=Math.max(.65,r*.002);
    c.strokeStyle=tint(.63);
    c.stroke();
  }
  c.restore();
}

class Space {
  constructor(canvas) {
    this.c = canvas.getContext('2d');
    this.plate = document.createElement('canvas');
    let state=118;
    const random=()=> (state=Math.imul(1664525,state)+1013904223>>>0)/4294967296;
    this.stars=Array.from({length:3700},()=>({
      x:random(), y:random(), z:random(), r:random(), speed:random()
    }));
  }

  resize(w,h) {
    const ratio=Math.min(window.devicePixelRatio||1, 2, 2600/Math.max(w,h));
    if (w === this.w && h === this.h && ratio === this.ratio) return;
    this.w=w; this.h=h; this.ratio=ratio;
    this.c.canvas.width=this.plate.width=Math.round(w*ratio);
    this.c.canvas.height=this.plate.height=Math.round(h*ratio);
    this.c.setTransform(ratio,0,0,ratio,0,0);
    const ctx=this.plate.getContext('2d');
    ctx.setTransform(ratio,0,0,ratio,0,0);
    this.count=Math.min(this.stars.length,Math.floor(460+w*h/545));
    for (const {x,y,r,z} of this.stars.slice(0,this.count)) {
      const size=.24+r**6*.86;
      ctx.fillStyle=z>.85?'#ffdebd':z>.42?'#abcdef':'#f9f3ff';
      ctx.globalAlpha=.21+.70*r;
      ctx.beginPath();
      ctx.arc(x*w,y*h,size,0,TAU);
      ctx.fill();
      if (r>.96) halo(ctx,x*w,y*h,size*5,'156,199,255',.36);
    }
  }

  draw(time,focus,flight,dx,dy) {
    const {w,h,c}=this;
    const rush = flight<1;
    c.clearRect(0,0,w,h);
    c.save();
    c.translate(w/2+dx,h/2+dy);
    const scale = 1.045+focus*.24;
    c.globalAlpha=1-focus*.51;
    const driftX=Math.sin(time*.055)*w*.012, driftY=Math.sin(time*.079)*h*.01;
    c.drawImage(this.plate,-w*scale/2+driftX,-h*scale/2+driftY,w*scale,h*scale);
    const center = Math.min(w,h);
    halo(c,0,-h*.05,center*.48,'94,136,226',.13);
    for(let i=0;i<Math.min(22,this.count/95);i++){
      const s=this.stars[i];
      c.globalAlpha=(.53+.37*Math.sin(time*(.3+s.speed)+i))*(1-focus*.5);
      spark(c,(s.x-.5)*w+driftX*1.5,(s.y-.5)*h+driftY*1.5,.85+s.r*1.24);
    }
    // Near stars keep travelling at different speeds, even when the mouse is still.
    for(let i=0;i<Math.min(230,this.count/9);i++){
      const s=this.stars[100+i];
      const x=((s.x*w+time*(2.3+12*s.z))%w)-w*.5;
      const y=((s.y*h+time*(.4+s.z*2.3))%h)-h*.5;
      c.globalAlpha=(1-focus*.63)*(.16+.62*s.r);
      c.fillStyle=i%3?'#cee5ff':'#fff2d6';
      const size=.52+1.25*s.r;
      c.fillRect(x,y,size,size);
    }
    if (!rush) {
      const pass=Math.floor(time/7), star=this.stars[pass%this.count];
      const t=(time%7)/1.35;
      if (t<1) {
        const x=(.18+.33*star.x-.44*t)*w, y=(-.48+.31*star.y)*h+t*w*.14;
        const tail=c.createLinearGradient(x,y,x+center*.19,y-center*.061);
        tail.addColorStop(0,'#daeeff'); tail.addColorStop(1,'#6699ff00');
        c.globalAlpha=Math.sin(t*Math.PI)*.8; c.strokeStyle=tail; c.lineWidth=1.15;
        c.beginPath(); c.moveTo(x,y); c.lineTo(x+center*.19,y-center*.061); c.stroke();
        spark(c,x,y,1.35);
      }
    }
    if(rush) {
      const speed=smooth(0,.4,flight)*(1-smooth(.66,1,flight));
      c.globalAlpha=1-smooth(.65,1,flight);
      halo(c,0,0,center*.75,'96,142,239',.39);
      const travel = (flight*.5 + smooth(0,1,flight)*.5)*4;
      for (let j=4;j>=0;j--) {
        const d = .70+j-travel;
        if(d>0) gate(c,center*.32/d,j,time*(j%2 ? .17 : -.17));
      }
      c.lineWidth=1;
      for(let i=0;i<500;i++){
        const s=this.stars[i], z=(s.z+5-travel*.68)%1+.03;
        const x=(s.x-.5)*w*.83/z, y=(s.y-.5)*h*.83/z;
        if(Math.abs(x)>w*.55||Math.abs(y)>h*.55) continue;
        c.globalAlpha=speed*clamp(1-z)*.92;
        c.strokeStyle=i%3?'#c4f7ff':'#ffc3e2';
        const tail=Math.max(.58,1-.15*speed/z);
        c.beginPath(); c.moveTo(x,y); c.lineTo(x*tail,y*tail); c.stroke();
      }
      c.globalAlpha=1;
      halo(c,0,0,center*(.065+.68*speed),'159,222,255',.75*speed);
    }
    c.restore();
  }

  trace(path, t, alpha) {
    const c=this.c;
    c.save();
    c.globalAlpha=alpha;
    c.strokeStyle='#afcef1';
    c.lineWidth=.85;
    c.beginPath();
    for (let i=0;i<=220;i++) c.lineTo(...path(i/220));
    c.stroke();
    // A short tapered arc follows the travelling light.
    for(let i=0;i<32;i++){
      c.globalAlpha=clamp(alpha*3*i/32);
      c.strokeStyle='#a1eeff';
      c.lineWidth=1.1;
      c.beginPath();
      c.moveTo(...path(t-(32-i)*.002));
      c.lineTo(...path(t-(31-i)*.002));
      c.stroke();
    }
    c.globalAlpha=clamp(alpha*4);
    spark(c,...path(t),1.6);
    c.restore();
  }
}
