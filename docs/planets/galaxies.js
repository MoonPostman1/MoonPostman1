// A single field of tidal streams. Endpoints follow the actual galaxy centres
// when the layout changes, so the sky and its hit targets stay registered.
class GalaxyFlow {
  constructor(parent) {
    this.canvas = document.createElement('canvas');
    this.canvas.setAttribute('aria-hidden', 'true');
    this.canvas.className = 'streams';
    parent.prepend(this.canvas);
    this.paths = [];
    this.cloud = null;
  }

  // Synthesize a soft cloud with structure at several scales. Only the
  // density is stored, so a continuous colour gradient can light the vapour.
  dust() {
    let seed=2391;
    const rand=()=> (seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296;
    const noise=Float32Array.from({length:256*256},()=>rand()-.5);
    const at=(x,y)=>noise[(y&255)*256+(x&255)];
    function cloud(x,y) {
      const a=Math.floor(x),b=Math.floor(y),u=smooth(0,1,x-a),v=smooth(0,1,y-b);
      return mix(mix(at(a,b),at(a+1,b),u),mix(at(a,b+1),at(a+1,b+1),u),v);
    }
    const tile=document.createElement('canvas');
    const w=tile.width=300,h=tile.height=180;
    const ctx=tile.getContext('2d'),pixels=ctx.createImageData(w,h);
    for(let i=0;i<w*h;i++) {
      const x=(i%w)/w*2-1,y=Math.floor(i/w)/h*2-1;
      const r=x*x+y*y;
      if(r>=1) continue;
      let a=x*3.3+2,b=y*3.6+.34*cloud(a*2,y*4),v=.55;
      for(let amp=.72;amp>.02;amp*=.59) {
        v+=amp*cloud(a,b);
        [a,b]=[1.71*a+1.23*b+33,-1.23*a+1.71*b-4];
      }
      pixels.data[i*4+3]=255*clamp(v)**2*(1-r)**2;
    }
    ctx.putImageData(pixels,0,0);
    return tile;
  }

  arrange(nodes,stage,ratio,portrait,types) {
    const key = [ratio,stage.width,stage.height,stage.top,portrait,...nodes.map(n=>n.system)].join('/');
    if(key===this.key) return;
    this.key=key;
    if(!this.cloud) this.cloud=this.dust();
    const canvas=this.canvas;
    const c=canvas.getContext('2d');
    canvas.width=Math.round(stage.width*ratio);
    canvas.height=Math.round(stage.height*ratio);
    c.setTransform(ratio,0,0,ratio,-stage.left*ratio,-stage.top*ratio);
    const locations=new Map(nodes.map(n=>[n.system,n]));
    const w=Math.min(stage.width,stage.height*(portrait?1.1:2.35)),h=stage.height;
    const offset=(n,x,y)=>({x:n.x+x*w,y:n.y+y*h});
    const size=Math.min(w*.59,h);
    const start=locations.get('product')||nodes[0];
    const extra=locations.get('other');
    let seed=89551;
    this.random=()=> (seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296;
    this.paths=[];
    c.globalCompositeOperation='lighter';

    // The two arms share a tangent at the principal nucleus. The outer
    // segments curl back through the violet and gold galaxies.
    const arm=(a,b,sign)=>{
      const near=locations.get(a),far=locations.get(b);
      if(!near&&!far) return;
      const joint=near||offset(start,sign*.265,-sign*.224);
      const end=far||offset(start,sign*.31,sign*.18);
      const path=[
        [start,offset(start,.139*sign,-.074*sign),
          offset(joint,-.128*sign,.015*sign),joint],
        [joint,offset(joint,(portrait?.249:.201)*sign,-.024*sign),
          offset(end,(portrait?.24:.202)*sign,-.113*sign),end],
        [end,offset(end,-.134*sign,.074*sign),
          offset(start,.105*sign,.127*sign),offset(start,.078*sign,.069*sign)]
      ];
      // If a new theme is waiting for classification, keep it on the same
      // arm instead of leaving the sixth nucleus isolated below the map.
      const keys=[a,b];
      if(sign===1&&extra) {
        path[2]=[end,offset(end,-.106,.059),offset(extra,.11,-.025),extra];
        path.push([extra,offset(extra,-.077,.018),offset(extra,-.11,-.012),offset(extra,-.14,-.033)]);
        keys.push('other');
      }
      const colors=[start.system,...keys,start.system].map(k=>types[k][1]);
      this.paint(c,path,colors,size,sign,keys);
    };
    arm('home','studio',-1);
    arm('tools','letters',1);

    // A soft falloff keeps the edges of the sky invisible on short screens.
    c.globalCompositeOperation='destination-in';
    c.globalAlpha=1;
    const fade=c.createLinearGradient(0,stage.top,0,stage.bottom);
    for(const [t,a] of [[0,0],[.12,1],[.89,1],[1,0]]) fade.addColorStop(t,'rgba(0,0,0,'+a+')');
    c.fillStyle=fade;
    c.fillRect(stage.left,stage.top,stage.width,stage.height);
  }

  paint(c,segments,colors,size,sign,keys) {
    const rand=this.random;
    const scatter=()=> (rand()+rand()+rand()+rand()-2)*1.72;
    const samples=200;
    const points=[];
    const steps=segments.length*samples;
    for(let i=0;i<steps;i++){
      const n=Math.floor(i/samples);
      const [p,a,b,q]=segments[n];
      const t=(i%samples)/samples,u=1-t;
      const coord=f=>u*u*u*p[f]+3*u*u*t*a[f]+3*u*t*t*b[f]+t*t*t*q[f];
      const slope=f=>u*u*(a[f]-p[f])+2*u*t*(b[f]-a[f])+t*t*(q[f]-b[f]);
      const vx=slope('x'), vy=slope('y'),len=Math.hypot(vx,vy)||1;
      const s=i/samples;
      const fade=smooth(0,.3,s)*(1-smooth(segments.length-1,segments.length-.09,s));
      const lum=(.88+.14*Math.sin(25*s+sign)+.13*Math.cos(s*43)+.08*Math.sin(s*95))*fade;
      const width=size*(.035+.013*Math.sin(6*s+sign)+.006*Math.cos(15*s));
      points.push({x:coord('x'),y:coord('y'),nx:-vy/len,ny:vx/len,lum,width});
    }
    this.paths.push({points,keys,sign,samples});
    const scale=clamp(size/680);
    const pigment=points.map((p,i)=>{
      const n=Math.floor(i/samples),t=(i%samples)/samples;
      const a=colors[n].split(','),b=colors[n+1].split(',');
      return a.map((v,j)=>Math.round(mix(+v,+b[j],smooth(.07,.95,t)))).join(',');
    });
    const mist=document.createElement('canvas');
    mist.width=this.cloud.width; mist.height=this.cloud.height;
    const light=mist.getContext('2d');
    light.drawImage(this.cloud,0,0);
    light.globalCompositeOperation='source-in';
    const paint=(x,y,rad,tint,dir,alpha,stretch)=>{
      light.fillStyle='rgb('+tint+')';
      light.fillRect(0,0,mist.width,mist.height);
      c.save();
      c.translate(x,y);
      c.rotate(dir);
      c.globalAlpha=clamp(alpha);
      c.drawImage(mist,-rad*stretch,-rad,2*rad*stretch,2*rad);
      c.restore();
    };
    for(let i=0;i<steps;i+=8){
      const {x,y,nx,ny,lum,width}=points[i];
      const angle=Math.atan2(-nx,ny);
      paint(x,y,size*.17,pigment[i],angle,.058*lum,1.24);
      paint(x,y,width*(2.1+rand()),pigment[i],angle+scatter()*.12,.10*lum,1.56);
    }
    for(let strand=0;strand<5;strand++) {
      const phase=rand()*TAU,spread=scatter()*.58,drift=rand()*13;
      for(let i=0;i<steps;i+=5) {
        const {x,y,nx,ny,lum,width}=points[i];
        const a=i/samples;
        const dis=width*(spread+.52*Math.sin(phase+drift*a)+.15*Math.sin(a*41+phase));
        const v=lum*(.66+.34*Math.sin(phase+23*a));
        paint(x+nx*dis,y+ny*dis,width*(.34+rand()*.65),pigment[i],Math.atan2(-nx,ny)+scatter()*.16,v*.16,2.16);
      }
    }
    // Interleaved point clouds hint at distant stars, not a solid ribbon.
    const granules=Math.round(550+scale**1.5*13700);
    for(let i=0;i<granules;i++){
      const k=Math.floor(rand()*steps), {x,y,nx,ny,lum,width}=points[k];
      const t=k/samples;
      const factor=rand();
      const across=width*(scatter()*(.12+factor*1.82)+.28*Math.sin(9*t+sign)+.116*Math.sin(t*41));
      const along=scatter()*size*.005;
      const px=x+across*nx+along*ny,py=y+across*ny-along*nx;
      const r=(.21+rand()*.53+Math.pow(rand(),17)*1.02)*(.59+.41*scale);
      c.globalAlpha=clamp(lum*(.11+rand()*.37));
      c.fillStyle=rand()<.18?'#ffeada':pigment[k];
      c.fillRect(px,py,r,r);
      if(i%90===0) halo(c,px,py,4.8*r,pigment[k],.73);
    }
    c.globalAlpha=1;
  }

  draw(c,time) {
    const focus=this.canvas.parentNode.querySelector('[data-cluster]:is(:hover,:focus-visible)')?.dataset.cluster;
    c.save();
    for(const {points,samples,sign,keys} of this.paths) {
      const highlighted=keys.includes(focus)||focus==='product';
      for(let k=0;k<3;k++) {
        const phase=((time/(sign===1?23:26)+k/3+(sign===1?.115:.286))%1)*(points.length/samples-.42);
        const head=Math.floor(phase*samples),p=points[head];
        const strength=p.lum*(highlighted?1:.69);
        if(strength<.02) continue;
        c.strokeStyle='#c7e6ff';
        for(let i=1;i<31&&i<head;i++){
          const a=points[head-i],b=points[head-i+1];
          c.globalAlpha=strength*(1-i/31)**2;
          c.lineWidth=.95;
          c.beginPath(); c.moveTo(a.x,a.y); c.lineTo(b.x,b.y); c.stroke();
        }
        c.globalAlpha=strength;
        spark(c,p.x,p.y,highlighted?1.72:1.24);
      }
    }
    c.restore();
  }
}
