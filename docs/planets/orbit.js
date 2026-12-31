(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const view = $('view'), title=view.querySelector('h1'), eyebrow=$('eyebrow');
  const root=document.documentElement, body=document.body;
  const all = selector => [...document.querySelectorAll(selector)];
  const head = document.querySelector('.heading');
  const links = all('#galaxies a');
  const worlds = all('#worlds .planet');
  const articles = all('#details article');
  if (!window.HTMLCanvasElement || !$('space').getContext('2d')) return;

  const space = new Space($('space'));
  const flow = new GalaxyFlow($('galaxies'));
  const firmament = document.querySelector('.firmament');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const tall = matchMedia('(max-width:740px) and (orientation:portrait), (max-aspect-ratio:9/10)');
  const short = matchMedia('(max-height:540px) and (orientation:landscape)');
  const originalTitle = document.title;
  const systems = new Map();
  const panels = new Map(articles.map(el => [el.dataset.id,el]));
  const types = {
    product:['PRODUCT & EDUCATION','121,177,255'],
    tools:['DESKTOP TOOLS','98,242,221'],
    studio:['IMAGE & WRITING','205,132,251'],
    home:['PERSONAL SPACE','245,115,178'],
    letters:['LUNAR LETTERS','255,192,99'],
    other:['MORE PROJECTS','255,152,97']
  };
  const skin = {
    ocean:'86,147,255', dune:'253,180,92', rift:'255,97,40', jade:'73,242,184',
    storm:'255,171,102', pearl:'255,119,186', ember:'255,104,49', frost:'143,192,248',
    ruby:'255,89,133', tide:'57,239,241', lilac:'195,137,255', nova:'121,186,251', luna:'254,191,109'
  };
  const letters = window.Letters;
  const pad = n => String(n).padStart(2,'0');
  const sphere = el => el.querySelector('.sphere');
  const artists = new WeakMap();
  const slug = el => el.hash.slice(1).replace(/^project\//,'');
  for (const el of worlds) {
    const icon = document.createElement('span');
    icon.className='sphere';
    icon.append(el.querySelector('img'));
    el.prepend(icon);
    if(el.dataset.art==='nova') {
      const id=Number(el.dataset.id);
      const color=(Math.imul(2654435761,id)>>>0)%360;
      el.style.setProperty('--tone','hsl('+color+' 84% 80%)');
      panels.get(el.dataset.id).style.setProperty('--tone','hsl('+color+' 84% 80%)');
      icon.firstChild.style.filter='hue-rotate('+(color-200)+'deg)';
    }
  }
  for(const link of links) {
    const key=link.dataset.cluster;
    const items=worlds.filter(world => world.dataset.system===key);
    const count=key==='letters' ? letters?.count||0 : items.length;
    link.hidden=!count;
    if(!count) continue;
    const name=link.querySelector('strong').textContent;
    const metric=count+(key==='letters'?' 篇来信':' 个项目');
    link.querySelector('small').textContent=metric;
    link.setAttribute('aria-label', name+'，'+metric);
    const style=getComputedStyle(link);
    const speed=parseFloat(style.getPropertyValue('--speed'));
    const angle=parseFloat(style.getPropertyValue('--angle'))*TAU/360;
    const depth=parseFloat(style.getPropertyValue('--depth'));
    systems.set(key,{key,link,name,items,img:link.querySelector('.disk img'),phase:0,speed,angle,depth});
  }
  if(!systems.size) return;
  $('letters').hidden=!systems.has('letters');

  let mode, group, chosen, currentHash=null;
  let paused=reduced.matches, entering=false, started=0, time=0, last=0, animation=0, refresh=true;
  let stage, portrait, low, grid=false, scenes=[], trails=[], notes=[], sun, letterPhase=0;
  let dx=0,dy=0,tx=0,ty=0, ambience, passage;
  const map=$('galaxies');
  const lightbox=$('post');
  const clearPosition = el => {
    for(const name of ['--x','--y','--d','--area','--below']) el.style.removeProperty(name);
  };
  // Only decode the maps visible in this view. A poster is present before the first frame.
  function position(el,x,y,d,art,below=.595,area=1,system='') {
    const style=el.style;
    style.setProperty('--x',x+'px');
    style.setProperty('--y',y+'px');
    style.setProperty('--d',d+'px');
    style.setProperty('--below',d*below+'px');
    style.setProperty('--area',d*area+'px');
    const layer=sphere(el);
    const node={el,d,x:stage.left+x,y:stage.top+y,art,system,layer};
    if(layer && art && !grid) prepare(node);
    scenes.push(node);
    return node;
  }
  function prepare(node) {
    const layer=node.layer;
    if(!artists.has(layer)) artists.set(layer,new Globe(layer,node.art,invalidate));
    node.spin=artists.get(layer);
    node.size=Math.round(Math.min(node.d*(devicePixelRatio||1),mode==='detail'||mode==='mail'?720:330));
  }
  function layoutOverview(w,h) {
    const compact=systems.size>5;
    // All five ports share the same projected plane. The extra port is only
    // used when a new project has not been assigned to one of these systems.
    const scale=Math.min(w,portrait?h*.735:h*2.02);
    const width=Math.min(w,portrait?h*1.1:h*2.35);
    const scene=portrait ? {
      product:[.50,.467,.752,.282,.54],
      studio:[.235,.203,.405,.272,.54],
      tools:[.757,.226,.402,.31,.61],
      home:[.243,.763,.404,.302,.57],
      letters:[.763,.748,.408,.292,.56],
      other:[.50,.835,.350,.224,.43]
    } : {
      product:[.5,.464,.45,.269,.525],
      studio:[.181,.296,.225,.273,.53],
      tools:[.773,.24,.222,.307,.61],
      home:[.234,.699,.241,.293,.56],
      letters:[.810,.654,.237,.278,.55],
      other:[.5,.799,.174,.215,.45]
    };
    for(const {key,link,angle,depth} of systems.values()) {
      const [u,v,size,below,area]=scene[key];
      const d=size*scale*(compact&&key==='product'?.83:1);
      const x=w/2+(u-.5)*width;
      const y=(compact&&key==='product'?v-.038:v)*h;
      const node=position(link,x,y,d,null,below,area,key);
      node.angle=angle;
      node.depth=depth;
    }
    flow.arrange(scenes,stage,space.ratio,portrait,types);
  }

  // Carry the selected galaxy's own spiral and tilt into its solar system.
  function lightSystem(w,h) {
    firmament.hidden=mode==='overview'||grid;
    if(firmament.hidden) { ambience=null; return; }
    const viewPlanet=mode==='detail'||mode==='mail', solo=group.items.length===1;
    const x=viewPlanet?scenes[0].x:stage.left+w*.5;
    const y=viewPlanet?scenes[0].y:stage.top+h*(solo?(portrait?.48:.5):.531);
    const span=viewPlanet?(portrait?w*1.19:Math.min(w*.861,h*1.52)):Math.min(w*(portrait?1.76:1.11),h*2.3);
    firmament.dataset.system=group.key;
    const style=firmament.style;
    const haze=viewPlanet?(mode==='mail'?.21:.16):solo?.34:.24;
    style.setProperty('--x',x+'px');
    style.setProperty('--y',y+'px');
    style.setProperty('--span',span+'px');
    style.setProperty('--angle',group.angle+'rad');
    style.setProperty('--depth',group.depth);
    style.setProperty('--haze',haze);
    if(firmament.firstElementChild.src!==group.img.src) firmament.firstElementChild.src=group.img.src;
    head.style.setProperty('--ice',getComputedStyle(group.link).getPropertyValue('--tone'));
    ambience={x,y,d:span,system:group.key,haze};
  }

  // The orbital map is stable. Only the texture and small satellites move.
  function layoutMembers(w,h) {
    const n=group.items.length;
    grid=n>(portrait?6:7);
    body.classList.toggle('grid',grid);
    if(grid) {
      const cols=portrait?2:Math.min(n,Math.max(3,Math.floor(w/230)));
      const size=Math.min(158,.5*w/cols);
      for(const el of group.items) {
        clearPosition(el);
        el.style.setProperty('--d',size+'px');
        el.style.setProperty('--below',size*.60+'px');
      }
      return;
    }
    const desktop = {
      1:[[.5,.50,.29]],
      2:[[.272,.525,.21],[.718,.46,.192]],
      3:[[.182,.458,.167],[.501,.6,.184],[.823,.396,.144]],
      4:[[.18,.407,.143],[.432,.665,.149],[.63,.343,.122],[.832,.626,.143]],
      5:[[.145,.443,.133],[.403,.326,.116],[.774,.296,.108],[.688,.696,.144],[.339,.716,.11]],
      6:[[.138,.425,.115],[.388,.324,.106],[.675,.316,.103],[.862,.571,.121],[.565,.719,.111],[.254,.709,.091]],
      7:[[.115,.402,.106],[.35,.319,.094],[.623,.318,.086],[.876,.412,.112],[.728,.691,.107],[.488,.729,.09],[.251,.693,.106]]
    };
    const mobile = {
      1:[[.5,.48,.433]],
      2:[[.375,.33,.354],[.628,.696,.34]],
      3:[[.262,.307,.3],[.711,.512,.305],[.30,.751,.276]],
      4:[[.258,.316,.27],[.74,.316,.242],[.25,.711,.245],[.729,.701,.285]],
      5:[[.237,.237,.237],[.75,.244,.211],[.5,.48,.224],[.237,.727,.228],[.759,.745,.231]],
      6:[[.237,.23,.221],[.74,.245,.195],[.265,.484,.218],[.74,.493,.228],[.237,.73,.214],[.755,.752,.216]]
    };
    const unit=Math.min(w,portrait?h*.756:h*(n===1?1.78:1.95));
    const width=Math.min(w,h*2.4);
    const coords=(portrait?mobile:desktop)[n];
    for(const [i,el] of group.items.entries()) {
      const [x,y,size]=coords[i];
      const ringed=['dune','pearl','lilac'].includes(el.dataset.art);
      el.title=el.querySelector('.label').textContent;
      position(el,w/2+(x-.5)*width,y*h,size*unit,el.dataset.art,ringed?.69:.60);
    }
    const cx=stage.left+w*.5,cy=stage.top+h*.531;
    if(n>=2 && !(portrait&&n===5)) sun={x:cx,y:cy,r:Math.min(h,w)*(low?.021:.017)};
    trails.push([cx,cy,width*.365,h*.255,-.12,.25]);
    trails.push([cx,cy,width*.446,h*.365,.11,.13]);
    if(!portrait) trails.push([cx,cy,width*.235,h*.17,-.17,.15]);
  }

  function layoutReader(w,h) {
    const isLetter=mode==='mail';
    const art=isLetter?'luna':chosen.dataset.art;
    const scale={pearl:.64,dune:.64,lilac:.79}[art]||1;
    const d=isLetter?(portrait?Math.min(.277*w,h*.202):Math.min(w*.264,h*.47)):
      (portrait?Math.min(.51*w,h*.302):Math.min(w*.321,h*.635));
    const diameter=d*scale;
    const x=portrait?w*.5:w*(isLetter?.244:.247), y=portrait?h*(isLetter?.163:.19):h*.507;
    const node=position(isLetter?lightbox:chosen,x,y,diameter,art);
    if(isLetter) {
      const radius=portrait?Math.min(w*.316,d*1.15):Math.min(w*.193,d*.82);
      const minor=portrait?Math.max(34,Math.min(h*.059,radius*.38)):radius*.43;
      trails.push([node.x,node.y,radius,minor,portrait?-.09:-.32,.40]);
      trails.push([node.x,node.y,radius*1.08,minor*1.34,.19,.20]);
    } else {
      trails.push([node.x,node.y,d*.676,d*.437,.26,.195]);
      trails.push([node.x,node.y,d*.73,d*.40,-.26,.119]);
    }
  }

  function layout() {
    endPassage();
    stage=view.getBoundingClientRect();
    portrait=tall.matches; low=short.matches;
    space.resize(root.clientWidth,body.clientHeight);
    scenes=[]; trails=[]; sun=null; grid=false;
    body.classList.remove('grid');
    const {width:w,height:h}=stage;
    if(mode==='overview') layoutOverview(w,h);
    else if(mode==='members') layoutMembers(w,h);
    else layoutReader(w,h);
    if(grid) visibleGrid();
    lightSystem(w,h);
    if(!group) head.style.removeProperty('--ice');
    invalidate();
  }

  function visibleGrid() {
    if(!grid) return;
    const list=$('worlds').getBoundingClientRect();
    scenes=[];
    for(const el of group.items) {
      const rect=el.getBoundingClientRect();
      if(rect.bottom<list.top || rect.top>list.bottom) continue;
      const node={el,layer:sphere(el),d:rect.width,art:el.dataset.art};
      prepare(node);
      scenes.push(node);
    }
    invalidate();
  }
  $('worlds').addEventListener('scroll',visibleGrid,{passive:true});
  function orbitPoint([x,y,a,b,angle],t) {
    const u=a*Math.cos(t*TAU), v=b*Math.sin(t*TAU);
    return [x+u*Math.cos(angle)-v*Math.sin(angle),y+v*Math.cos(angle)+u*Math.sin(angle)];
  }

  function stardust(ctx,node,motion,color,angle,flat,diameter,density) {
    const {x,y,d}=node;
    ctx.save();
    ctx.translate(x,y);
    ctx.rotate(angle);
    ctx.fillStyle='rgb('+color+')';
    for(let i=0;i<density;i++) {
      const {x:a,y:b,r,z,speed}=space.stars[i];
      const radius=d*diameter*(1+(r+b-1)*.28);
      const u=TAU*(a+motion*(1.45-b*.58));
      const size=.38+z**6*(1.65+Math.min(1.5,d/180));
      ctx.globalAlpha=(.20+.8*r)*(.63+.37*Math.cos(speed*TAU+motion*120));
      const px=Math.cos(u)*radius,py=flat*Math.sin(u)*radius;
      if(node.art==='frost'||node.art==='rift') {
        ctx.fillRect(px,py,size*(1+.9*speed),size);
      } else {
        ctx.beginPath(); ctx.arc(px,py,size*.5,0,TAU); ctx.fill();
      }
    }
    ctx.restore();
  }
  function satellite(c,node,t,rx,ry,a,r,glow) {
    const p=orbitPoint([node.x,node.y,rx*node.d,ry*node.d,a],t);
    const [x,y]=p, s=Math.max(2,r*node.d);
    // Keep orbiting moons from passing over fixed, clickable labels.
    if(mode!=='detail') {
      const approach=(y-node.y+s)/node.d;
      const fade=1-smooth(.50,.64,approach);
      if(!fade) return;
      c.globalAlpha=fade;
    }
    halo(c,x,y,s*2.33,glow,.34);
    const shade=c.createRadialGradient(x-.56*s,y-.64*s,s*.04,x,y,s);
    shade.addColorStop(0,'#fffbde');
    shade.addColorStop(.52,'rgb('+glow+')');
    shade.addColorStop(.94,'#18162d');
    shade.addColorStop(1,'#7789a8');
    c.fillStyle=shade; c.beginPath(); c.arc(x,y,s,0,TAU); c.fill();
    c.globalAlpha=1;
  }
  function drawMap(t) {
    if(grid) return;
    const c=space.c;
    c.save();
    if(passage) {
      const {alpha,x,y,s,pivot}=passage;
      if(alpha<.001) { c.restore(); return; }
      c.globalAlpha=alpha;
      c.translate(x,y);
      c.scale(s,s);
      c.translate(-pivot.x,-pivot.y);
    }
    if(mode==='overview') flow.draw(c,t);
    for (const [i,path] of trails.entries()) {
      const [x,y,a,b,angle,opacity]=path;
      c.save(); c.globalAlpha=opacity; c.strokeStyle=mode==='mail'?'#f7cf81':'#b4d9ff';
      c.lineWidth=.88;
      if(i===1) c.setLineDash([2,6]);
      c.beginPath(); c.ellipse(x,y,a,b,angle,0,TAU); c.stroke();
      c.restore();
      if(i<2) {
        const phase=t/(i? -44:32)+.09+.39*i;
        const pt=orbitPoint(path,phase);
        c.globalAlpha=.76; spark(c,...pt,1.36); c.globalAlpha=1;
        const tail=orbitPoint(path,phase-(i?-.07:.07));
        const trace=c.createLinearGradient(...pt,...tail);
        trace.addColorStop(0,mode==='mail'?'#ffe4ac':'#baeaff');
        trace.addColorStop(1,'#a5cdfa00');
        c.strokeStyle=trace; c.lineWidth=1.16;
        c.beginPath();
        for(let j=0;j<=25;j++) c.lineTo(...orbitPoint(path,phase+(i?1:-1)*.0028*j));
        c.stroke();
      }
    }
    if(sun) {
      const {x,y,r}=sun;
      halo(c,x,y,r*12,'236,147,84',.48);
      halo(c,x,y,r*4,'255,181,83',.86);
      halo(c,x,y,r*2,'255,240,152',1);
      c.fillStyle='#fffae6'; c.beginPath(); c.arc(x,y,r*.81,0,TAU); c.fill();
      c.save(); c.translate(x,y); c.rotate(-.15); c.scale(1,.035);
      halo(c,0,0,r*12,'255,218,152',.88); c.restore();
    }
    for(const node of scenes) {
      const {x,y,d,system,art}=node;
      const color=system?types[system][1]:skin[art];
      if(!art) {
        halo(c,x,y,d*.61,color,system==='product'?.26:.19);
        stardust(c,node,t/80,color,node.angle,node.depth,.46,system==='product'?500:230);
        continue;
      }
      halo(c,x,y,d*1.16,color,.35);
      if(art==='pearl') {
        stardust(c,node,t/65,color,-.295,.213,1.13,630);
        satellite(c,node,.55+t/28,.97,.7,-.3,.095,'235,157,230');
      } else if(art==='luna') {
        stardust(c,node,t/82,color,-.31,.36,.87,860);
        stardust(c,node,-t/126,'255,229,172',.19,.58,.856,360);
      } else if(art==='rift') {
        stardust(c,node,t/50,'241,135,76',.385,.56,.72,227);
        stardust(c,node,t/42,'246,205,171',.42,.55,.66,96);
      } else if(art==='jade') {
        satellite(c,node,t/23+.87,.73,.64,-.7,.11,'168,223,199');
        satellite(c,node,-t/18+.46,.92,.69,-.2,.061,'222,184,126');
      } else if(art==='ocean') {
        satellite(c,node,t/38-.04,.70,.50,.03,.084,'186,194,224');
      } else if(art==='frost') {
        stardust(c,node,-t/35,'174,223,252',-.94,.35,.76,720);
        stardust(c,node,-t/42,'245,245,250',-.94,.35,.89,260);
      } else if(art==='ember') {
        for(let k=0;k<43;k++) {
          const u=k*TAU/43+t*.13;
          halo(c,x+d*.49*Math.sin(u),y+d*.49*Math.cos(u),d*(.12+.03*Math.sin(k*63+2.5*t)),'254,97,22',.42);
        }
      } else if(art==='ruby') {
        satellite(c,node,t/29+.73,.83,.65,-.4,.125,'239,131,144');
      } else if(art==='nova') {
        const seed=Number(node.el.dataset.id);
        stardust(c,node,t/(37+seed%24),color,seed%56*.087,.23+(seed%37)/55,.74,90+seed%461);
        if(seed%3) satellite(c,node,t/31+.34,.82,.64,seed%19,.067,color);
      }
    }
    c.restore();
  }

  function initLetters() {
    const visible=all('#mail li').map((el,i)=>({el,i})).filter(({el})=>!el.hidden);
    const count=Math.min(4,visible.length);
    for(const btn of notes) btn.remove();
    notes=[];
    for(let i=0;i<count;i++) {
      const button=document.createElement('button');
      button.type='button'; button.className='envelope';
      const {el,i:index}=visible[Math.floor(i*visible.length/count)];
      const name=el.querySelector('.mail-title').textContent;
      button.title=name; button.setAttribute('aria-label','打开来信，'+name);
      button.innerHTML='<svg aria-hidden="true" viewBox="0 0 34 28"><rect x="2" y="4" width="30" height="20" rx="3"/><path d="M3 6l14 11L31 6M3 23l10-9m18 9-10-9"/></svg>';
      button.addEventListener('click',()=>letters.open(index));
      lightbox.append(button); notes.push(button);
    }
    invalidate();
  }
  $('mail').querySelector('select')?.addEventListener('change',initLetters);
  function drawLetters(dt) {
    const {x,y}=scenes[0];
    // One path and one phase keep envelopes apart. Freeze the orbit while aiming.
    if(!paused&&!notes.some(btn=>btn.matches(':hover,:focus-visible'))) letterPhase+=dt/66;
    for(const [index,note] of notes.entries()) {
      const [px,py]=orbitPoint(trails[0], index/notes.length+.427+letterPhase);
      note.style.transform='translate('+(px-x)+'px,'+(py-y)+'px) rotate('+(index%2?12:-17)+'deg)';
    }
  }
  function invalidate() {
    refresh=true;
    if(!animation && !document.hidden) animation=requestAnimationFrame(render);
  }
  function render(now) {
    animation=0;
    if(document.hidden) return;
    const dt=last?Math.min((now-last)/1000,.08):0;
    if(!refresh && dt>0 && dt<.014) {
      animation=requestAnimationFrame(render); return;
    }
    refresh=false; last=now;
    if(!paused) {
      time+=dt;
      // Keep a single rotation phase across the small map and its expanded sky.
      for(const system of systems.values()) {
        system.phase=(system.phase+dt/system.speed*(group===system?.31:1))%1;
      }
      const speed=1-Math.exp(-dt*3.2);
      dx=mix(dx,tx,speed); dy=mix(dy,ty,speed);
    }
    const flight=entering?clamp((now-started)/2060):1;
    const close=mode==='mail'||mode==='detail';
    space.draw(time,close?.66:0,flight,dx,dy);
    if(entering && flight===1) finishFlight();
    if(!entering) {
      if(passage) movePassage(now);
      if(!map.hidden) for(const {img,phase} of systems.values()) img.style.transform='rotate('+phase+'turn)';
      if(!firmament.hidden) {
        const system=systems.get(firmament.dataset.system);
        if(system) firmament.firstElementChild.style.transform='rotate('+system.phase+'turn)';
      }
      drawMap(time);
      for(const node of scenes) node.spin?.draw(time,node.size);
      if(mode==='mail') drawLetters(dt);
    }
    if(!paused||entering) animation=requestAnimationFrame(render);
  }
  function updateControls() {
    if(paused) endPassage();
    body.classList.toggle('paused',paused);
    const action=paused?'播放动画':'暂停动画';
    $('motion').title=action; $('motion').setAttribute('aria-label',action);
    invalidate();
  }
  function transition(el,frames) {
    if(!el?.animate||paused||entering) return;
    el.getAnimations().forEach(a=>a.cancel());
    el.animate(frames,{duration:680,easing:'cubic-bezier(.19,.74,.17,1)'});
  }
  // The same spiral expands into the sky behind the planets. The scene,
  // its light and the clickable targets all scale around that nucleus.
  function beginPassage(port,sky,reverse) {
    if(!port||!sky||paused||grid) return false;
    const system=systems.get(port.system);
    const mail=system.key==='letters' ? $('mail') : null;
    const actor=mail?lightbox:$('worlds');
    passage={port,sky,reverse,actor,mail,pivot:reverse?port:sky,start:performance.now()};
    firmament.hidden=map.hidden=actor.hidden=false;
    if(mail) mail.hidden=false;
    if(reverse) {
      // Let the outgoing contents recede with their galaxy. They are decorative
      // for these last frames; all input belongs to the new view.
      actor.inert=true;
      if(mail) mail.inert=true;
      else for(const world of system.items) world.hidden=false;
    }
    for(const el of [actor,map,head,mail]) el?.getAnimations().forEach(a=>a.cancel());
    port.el.classList.add('in-focus');
    map.style.transformOrigin=(port.x-stage.left)+'px '+(port.y-stage.top)+'px';
    if(!mail) actor.style.transformOrigin=(sky.x-stage.left)+'px '+(sky.y-stage.top)+'px';
    movePassage(passage.start);
    return true;
  }

  function movePassage(now) {
    const {port,sky,reverse,actor,mail}=passage;
    const elapsed=clamp((now-passage.start)/(reverse?675:815));
    if(elapsed>=1) { endPassage(); return; }
    const t=reverse?1-elapsed:elapsed;
    const k=smooth(0,.93,t);
    const x=mix(port.x,sky.x,k), y=mix(port.y,sky.y,k);
    const shift=(p,s)=>'translate3d('+(x-p.x)+'px,'+(y-p.y)+'px,0) scale('+s+')';
    const total=sky.d/port.d;
    const visible=1-smooth(.03,.54,t);
    const growth=total**k;
    const near=smooth(.33,.91,t), scale=mix(.39,1,k);
    map.style.opacity=visible;
    map.style.transform=shift(port,growth);
    map.style.pointerEvents=visible<.72?'none':'';
    firmament.style.transform=shift(sky,growth/total)+' rotate(var(--angle)) scaleY(var(--depth))';
    firmament.style.opacity=mix(1,sky.haze,smooth(.22,.94,t));
    actor.style.opacity=near;
    actor.style.transform=shift(sky,scale);
    actor.style.pointerEvents=near<.72?'none':'';
    head.style.opacity=reverse?smooth(.54,.14,t):smooth(.27,.7,t);
    if(mail) {
      const readable=smooth(.63,.955,t);
      mail.style.opacity=readable;
      mail.style.transform='translateX('+(1-readable)*24+'px)';
      mail.style.pointerEvents=readable<.72?'none':'';
    }
    Object.assign(passage,{alpha:reverse?visible:near,x,y,s:reverse?growth:scale});
  }

  function endPassage() {
    if(!passage) return;
    const {port,actor,mail,reverse}=passage;
    passage=null;
    port.el.classList.remove('in-focus');
    for(const el of [actor,map,firmament,head,mail]) {
      for(const prop of ['transform','opacity','transform-origin','pointer-events']) el?.style.removeProperty(prop);
    }
    if(reverse) {
      actor.hidden=true;
      actor.inert=false;
      if(mail) { mail.hidden=true; mail.inert=false; }
      else for(const world of systems.get(port.system).items) world.hidden=true;
    }
    map.hidden=mode!=='overview';
    firmament.hidden=mode==='overview'||grid;
  }

  function fly() {
    endPassage();
    entering=true;
    started=performance.now();
    body.classList.add('flying');
    $('skip').hidden=false;
    invalidate();
  }
  function finishFlight(focus=false) {
    if(!entering) return;
    body.classList.remove('flying');
    entering=false;
    if(focus||document.activeElement===$('skip')) title.focus({preventScroll:true});
    $('skip').hidden=true;
    transition(map,[{opacity:0,transform:'scale(.85)'},{opacity:1,transform:'none'}]);
    for(const link of links) {
      transition(link.querySelector('.caption'),[{opacity:0},{opacity:0,offset:.35},{opacity:1}]);
    }
    transition(head,[{opacity:0,transform:'translateY(-10px)'},{opacity:1,transform:'none'}]);
    invalidate();
  }
  function pager(items) {
    $('steps').replaceChildren();
    for(const el of items) {
      const step=document.createElement('a');
      const name=el.querySelector('.label').textContent;
      step.href=el.hash; step.title=name; step.className=el.dataset.art;
      step.setAttribute('aria-label',name);
      if(el===chosen) step.setAttribute('aria-current','page');
      if(el.dataset.art==='nova') step.style.setProperty('--tone',el.style.getPropertyValue('--tone'));
      $('steps').append(step);
    }
    $('steps').classList.toggle('long',items.length>7);
    const dot=$('steps').querySelector('[aria-current]');
    if(dot) $('steps').scrollLeft=dot.offsetLeft-$('steps').offsetLeft-$('steps').clientWidth/2+dot.offsetWidth/2;
  }
  function route(initial=false, direction=0) {
    if(currentHash===location.hash) return;
    endPassage();
    const before=mode, oldGroup=group, oldChosen=chosen;
    const oldSky=ambience,oldScenes=scenes;
    currentHash=location.hash;
    finishFlight();
    const key=location.hash.startsWith('#/')?location.hash.slice(2):'';
    const requested=location.hash.slice(1).replace(/^project\//,'');
    chosen=worlds.find(el=>slug(el)===requested);
    group=systems.get(chosen?chosen.dataset.system:key);
    mode=chosen?'detail':group?.key==='letters'?'mail':group?'members':'overview';
    body.dataset.mode=mode;

    const open=mode==='overview', members=mode==='members', detail=mode==='detail', mail=mode==='mail';
    const dots=detail&&group.items.length>1;
    map.hidden=!open;
    map.inert=!open;
    $('worlds').hidden=open||mail;
    $('worlds').inert=detail;
    $('details').hidden=!detail;
    $('post').hidden=!mail;
    $('mail').hidden=!mail;
    $('back').hidden=open;
    $('back').href=detail?'#/'+group.key:'#/';
    $('back').querySelector('span').textContent=detail?group.name:'全部星系';
    $('back').setAttribute('aria-label',detail?'返回'+group.name:'返回全部星系');
    head.hidden=detail||mail;
    $('replay').hidden=!open;
    $('guide').hidden=dots;
    $('pager').hidden=!dots;
    $('index').hidden=!detail&&!mail;
    $(mail?'overview':'letters').removeAttribute('aria-current');
    $(mail?'letters':'overview').setAttribute('aria-current','page');
    title.textContent=group?.name||'我的星系';
    eyebrow.textContent=group?types[group.key][0]:'GALAXY ATLAS';
    for(const el of worlds) {
      el.hidden=detail ? el!==chosen : el.dataset.system!==group?.key;
      el.tabIndex=detail?-1:0;
    }
    for(const panel of articles) panel.hidden=panel.dataset.id!==chosen?.dataset.id;
    const article=chosen&&panels.get(chosen.dataset.id);
    const selected=article?.querySelector('h2');
    document.title=open?originalTitle:(selected?.textContent||group.name)+' · MoonPostman1';
    const defaultTip='点击星系，探索项目与来信';
    const hint=mail?'点击信封，打开一封来信':detail?'查看项目仓库，了解更多':members?'点击星球，查看项目场景与功能':defaultTip;
    $('guide').querySelector('span').textContent=hint;
    $('stats').querySelector('span').textContent=open
       ? worlds.length+' 个项目'+(letters?.count?'   /   '+letters.count+' 篇来信':'')
       : mail?'月球来信':group.name+'   /   '+group.items.length+' 个项目';
    $('index').textContent=detail?pad(group.items.indexOf(chosen)+1)+' / '+pad(group.items.length):'';
    if(mail) initLetters();
    if(dots) pager(group.items);
    $('details').scrollTop=0;
    if(!detail && before!=='detail') $('worlds').scrollTop=0;
    layout();
    if(!initial) {
      const returned=open&&oldGroup?oldGroup.link:members&&oldChosen&&oldGroup===group?oldChosen:null;
      const stop=returned||selected||(mail?$('mail').querySelector('.mail-heading h2'):title);
      stop?.focus({preventScroll:!grid});
      const zooming=open&&oldGroup&&before!=='detail'?
        beginPassage(scenes.find(n=>n.system===oldGroup.key),oldSky,true):
        before==='overview'&&group&&!detail&&
        beginPassage(oldScenes.find(n=>n.system===group.key),ambience,false);
      if(zooming) { invalidate(); return; }
      if(detail||mail) {
        const flip=before==='detail'&&direction;
        const read=mail?$('mail'):article;
        transition(read,[{opacity:0,transform:'translateX('+(flip?direction*46:32)+'px)'},{opacity:1,transform:'none'}]);
        const sky=mail?$('post'):chosen;
        transition(sphere(sky),[{opacity:.18,scale:flip?'.73':'.32'},{opacity:1,scale:'1'}]);
      } else {
        const stars=open?map:$('worlds');
        transition(stars,[{opacity:0,transform:'scale('+(returned?1.15:.63)+')'},{opacity:1,transform:'none'}]);
        transition(head,[{opacity:0},{opacity:1}]);
      }
    }
    invalidate();
  }

  function go(hash,direction=0) {
    if(location.hash===hash) return;
    // Returning through the page controls should not trap Back in an endless two-view loop.
    if(history.state?.parent===hash) { history.back(); return; }
    const swapping=mode==='detail'&&group.items.some(el=>el.hash===hash);
    const state=swapping?history.state:{parent:location.hash||'#/'};
    history[swapping?'replaceState':'pushState'](state,'',hash);
    route(false,direction);
  }
  function moveFocus(horizontal,vertical=0) {
    const nodes=group?group.items:links.filter(el=>!el.hidden);
    const current=nodes.indexOf(document.activeElement);
    if(current<0||grid) {
      const dir=horizontal||vertical;
      const next=current<0?(dir>0?0:nodes.length-1):(current+dir+nodes.length)%nodes.length;
      nodes[next]?.focus({preventScroll:!grid});
      return;
    }
    // In the map use the nearest neighbour in the direction of the arrow.
    // Tab retains the stable reading order, independent of the screen ratio.
    const from=scenes.find(n=>n.el===nodes[current]);
    if(!from) return;
    let best,score=Infinity;
    for(const node of scenes) {
      const x=(node.x-from.x)/stage.width,y=(node.y-from.y)/stage.height;
      const along=x*horizontal+y*vertical,cross=Math.abs(x*vertical-y*horizontal);
      if(along<=.04||along<.55*cross) continue;
      const cost=along+.92*cross;
      if(cost<score) { score=cost; best=node; }
    }
    best?.el.focus({preventScroll:true});
  }

  function step(direction) {
    if(mode==='mail') return letters.step(direction);
    if(mode==='detail') {
      const {items}=group, index=items.indexOf(chosen);
      go(items[(index+direction+items.length)%items.length].hash,direction);
    } else {
      moveFocus(direction);
    }
  }
  document.addEventListener('click',event=>{
    const link=event.target.closest('a[href^="#"]');
    if(!link||event.defaultPrevented||event.button!==0||event.altKey||event.metaKey||event.ctrlKey||event.shiftKey) return;
    event.preventDefault(); go(link.hash);
  });
  $('motion').addEventListener('click',()=>{paused=!paused; updateControls();});
  $('replay').addEventListener('click',()=>{fly(); $('skip').focus({preventScroll:true});});
  $('skip').addEventListener('click',()=>finishFlight(true));
  $('prev').addEventListener('click',()=>step(-1));
  $('next').addEventListener('click',()=>step(1));
  document.addEventListener('keydown',event=>{
    if(event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||event.defaultPrevented||
       event.target.closest('select,textarea,input,[contenteditable="true"]')) return;
    if(entering) {
      if(['Enter','Escape',' '].includes(event.key)){event.preventDefault(); finishFlight(true);}
      return;
    }
    if(event.key==='Escape'&&mode!=='overview') {event.preventDefault(); go($('back').hash);}
    else if((event.key==='ArrowUp'||event.key==='ArrowDown')&&(mode==='members'||mode==='overview')&&!grid) {
      event.preventDefault(); moveFocus(0,event.key==='ArrowUp'?-1:1);
    } else if(event.key==='ArrowLeft'||event.key==='ArrowRight') {
      event.preventDefault(); step(event.key==='ArrowLeft'?-1:1);
    }
  });
  let finger=null;
  view.addEventListener('touchstart',e=>{
    finger=e.touches.length===1 && !e.target.closest('select,button,.repo,.mail-preview a')?e.touches[0]:null;
  },{passive:true});
  view.addEventListener('touchend',e=>{
    const start=finger; finger=null;
    if(!start||e.touches.length||entering||!['detail','mail'].includes(mode)) return;
    const touch=e.changedTouches[0];
    const delta=touch.clientX-start.clientX;
    if(Math.abs(delta)>54&&Math.abs(delta)>1.75*Math.abs(touch.clientY-start.clientY)) step(delta<0?1:-1);
  },{passive:true});
  view.addEventListener('touchcancel',()=>{finger=null;},{passive:true});
  // Mac trackpads send horizontal wheel bursts. Trigger at most once per gesture,
  // and always leave vertical scrolling, pinch-to-zoom and browser shortcuts alone.
  let burst=0, lastWheel=0, locked=false;
  view.addEventListener('wheel',event=>{
    if(mode!=='detail'||group.items.length<2||event.ctrlKey||event.altKey||
       Math.abs(event.deltaX)<1.45*Math.abs(event.deltaY)||!event.deltaX) return;
    if(event.cancelable) event.preventDefault();
    if(event.timeStamp-lastWheel>220) { burst=0; locked=false; }
    lastWheel=event.timeStamp;
    if(locked) return;
    burst+=event.deltaX*(event.deltaMode===1?16:1);
    if(Math.abs(burst)>52) {locked=true; step(Math.sign(burst));}
  },{passive:false});
  let drag=null;
  view.addEventListener('pointerdown',e=>{
    if(mode==='detail'&&e.pointerType==='mouse'&&e.button===0&&!e.target.closest('#details,a,button')) {
      drag=[e.clientX,e.clientY]; view.setPointerCapture(e.pointerId);
    }
  });
  view.addEventListener('pointerup',e=>{
    if(!drag) return;
    const x=e.clientX-drag[0], y=e.clientY-drag[1]; drag=null;
    if(Math.abs(x)>48&&Math.abs(x)>Math.abs(y)*1.4) step(x<0?1:-1);
  });
  view.addEventListener('lostpointercapture',()=>{drag=null;});
  document.addEventListener('pointermove',e=>{
    if(e.pointerType==='mouse') {tx=(.5-e.clientX/innerWidth)*16; ty=(.5-e.clientY/innerHeight)*11;}
  },{passive:true});
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden){cancelAnimationFrame(animation); animation=0; last=0;}
    else invalidate();
  });
  for(const event of ['popstate','hashchange']) window.addEventListener(event,()=>route());
  window.addEventListener('resize',layout,{passive:true});
  reduced.addEventListener('change',()=>{
    paused=reduced.matches;
    if(paused) finishFlight();
    updateControls();
  });
  root.classList.add('active');
  route(true);
  updateControls();
  if(!location.hash&&!paused) fly();
})();
