(() => {
  const $ = id => document.getElementById(id);
  const planets = [...document.querySelectorAll('.planet')];
  const panels = [...document.querySelectorAll('article')];
  if (!planets.length || !window.HTMLCanvasElement || !$('space').getContext('2d')) return;

  const space = new Space($('space'));
  const globes = new WeakMap();
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const narrow = matchMedia('(max-width:740px), (max-aspect-ratio:9/10)');
  const landscape = matchMedia('(max-height:560px) and (orientation:landscape)');
  const count = planets.length;
  const pageSize = 7;
  const pages = Math.ceil(count / pageSize);
  const current = () => planets.findIndex(el => el.hash === location.hash);
  const digits = n => String(n).padStart(2,'0');
  const heading = document.title;
  let selected = -1, page = 0, paused = reduced.matches;
  let w,h,compact,tracks,places,destination;
  let flight = 1, began = 0, clock = 0, previousTime = 0, frameId = 0;
  let focus = 0, target = -1, anim = null;
  let mx=0, my=0, dx=0, dy=0;

  function layout() {
    w=document.documentElement.clientWidth;
    h=document.documentElement.clientHeight;
    compact = narrow.matches && !landscape.matches;
    space.resize(w,h);
    const short = landscape.matches;
    const top = document.querySelector('header').offsetHeight;
    const free = compact ? h-top-125 : h;
    const cx = w*.50, cy = compact ? top+free*.46 : h*.46;
    const u = compact ? Math.min(w,free*.66,565) : Math.min(w*.64,h);
    const unit = Math.min(w, h*2.05);
    const tilt = compact ? free*.064 : h*.094;
    const rw = compact ? w*.341 : unit*.38;
    const rh = compact ? free*.359 : h*.311;
    tracks = [1,.764,.565].map((f,i) => t => [
      cx+f*rw*Math.cos(TAU*t),
      cy+f*(rh*Math.sin(TAU*t)-tilt*Math.cos(TAU*t)) + (i===2? h*.012:0)
    ]);
    const spread = mix(13,21,smooth(390,585,free));
    const slots = compact ? [
      [0,0,.272], [0,231,.164], [0,180+spread,.151], [0,53,.19],
      [0,spread,.157], [0,126,.144], [0,305,.136]
    ] : [
      [0,0,.285], [0,234,.158], [0,185,.139], [0,58,.202],
      [0,3,.154], [1,128,.112], [1,302,.10]
    ];
    const start = page*pageSize;
    const visible = planets.slice(start,start+pageSize);
    // Keep the pink home world in the middle even when repositories are reordered.
    const home = visible.findIndex(el=>el.classList.contains('pearl'));
    if (home>0) visible.unshift(...visible.splice(home,1));
    places=visible.map((el,i) => {
      const [ring,angle,ratio] = slots[i];
      const [x,y] = i===0?[cx,cy]:tracks[ring](angle/360);
      const d = Math.round(Math.max(short?33:46,u*ratio));
      el.style.setProperty('--d',d+'px');
      el.style.zIndex = i===0?'2':'1';
      if (typeof Globe === 'function' && !globes.has(el) && !paused) {
        const art = Object.keys(rotationAxes).find(key=>el.classList.contains(key));
        if (art) globes.set(el,new Globe(el,art,requestFrame));
      }
      return { el, x, y, d, i, id:planets.indexOf(el), globe:globes.get(el) };
    });
    const ringed = target >= 0 && planets[target].matches('.pearl,.lilac');
    const spaceAbove = selected >= 0 ? $('details').offsetTop - top
      : w<=740 && h<=735 && h>=w ? h*.19 : Math.min(h*.25,w*.55);
    destination = compact
      ? {x:w*.5, y:top+spaceAbove*.5, d:Math.min(w*.47,spaceAbove*.82)}
      : {x:w*(short ? .22 : .255), y:h*.478,
         d:Math.min(h*.59, w*(ringed ? (short ? .21 : .25) : .336))};
    planets.forEach((el,i)=>{
      el.hidden=Math.floor(i/pageSize)!==page;
      if (el.hidden && globes.has(el)) {
        globes.get(el).layer?.remove();
        globes.delete(el);
      }
    });
    requestFrame();
  }

  function controls() {
    const detail=selected>=0, flying=flight<1;
    document.body.classList.toggle('focused',detail);
    document.body.classList.toggle('flying',flying);
    $('worlds').inert=detail || flying;
    $('back').hidden=!detail;
    $('skip').hidden=!flying;
    $('replay').disabled=flying;
    $('motion').hidden=detail||flying||pages>1;
    $('motion').title=paused?'播放动效':'暂停动效';
    $('motion').setAttribute('aria-label',$('motion').title);
    $('motion').querySelector('path').setAttribute('d',paused?'M8 5v14l10-7Z':'M9 6v12M15 6v12');
    $('steps').hidden=flying || (detail ? count<2 : pages<2);
    $('previous').setAttribute('aria-label',detail?'上一个项目':'上一组星球');
    $('next').setAttribute('aria-label',detail?'下一个项目':'下一组星球');
    $('steps').querySelector('output').textContent=detail
      ? digits(selected+1)+' / '+digits(count)
      : digits(page+1)+' / '+digits(pages);
    $('details').hidden=!detail;
    panels.forEach((panel,i)=>{panel.hidden=i!==selected;});
    document.title=detail ? panels[selected].querySelector('h2').textContent+' · 我的星球' : heading;
  }

  function show(id, instant=false) {
    flight=1;
    const old=selected;
    selected=id;
    if(id>=0) page=Math.floor(id/pageSize);
    target=id>=0?id:old;
    controls();
    layout();
    const immediate=instant||paused||reduced.matches;
    // Keep a single object in flight from its map position to the detail view.
    const end=id>=0?1:0;
    if(immediate) focus=end;
    anim=focus===end ? null : {start:performance.now(), from:focus, to:end};
    if(id>=0) {
      if(old>=0 && !immediate) {
        for (const layer of planets[id].querySelectorAll('img,.globe')) {
          layer.animate([{opacity:0},{opacity:1}],{duration:420,easing:'ease-out'});
        }
      }
      $('details').scrollTop=0;
      panels[id].querySelector('h2').focus({preventScroll:true});
      if(!immediate) panels[id].animate([
        {opacity:0,transform:'translateY(16px)'},{opacity:1,transform:'none'}
      ],{duration:430,delay:old>=0?0:180,fill:'backwards',easing:'ease-out'});
    } else {
      if(old>=0) planets[old].focus({preventScroll:true});
    }
    requestFrame();
  }

  function select(id) {
    if(id===selected) return;
    const url = planets[id].hash;
    if(selected<0) history.pushState({fromMap:true},'',url);
    else history.replaceState(history.state,'',url);
    show(id);
  }

  function back() {
    if(selected<0) return;
    if(history.state?.fromMap) history.back();
    else {
      history.replaceState(null,'',location.pathname+location.search);
      show(-1);
    }
  }

  function step(direction) {
    if(selected>=0) select((selected+direction+count)%count);
    else if(pages>1) {
      page=(page+direction+pages)%pages;
      controls(); layout();
    }
  }

  function play() {
    if(selected>=0) {
      history.replaceState(null,'',location.pathname+location.search);
      show(-1,true);
    }
    began=null;
    flight=0;
    focus=0; anim=null;
    controls();
    requestFrame();
  }

  function skip() {
    if(flight>=1) return;
    flight=1;
    controls();
    requestFrame();
  }

  function requestFrame() {
    if(!frameId && !document.hidden) frameId=requestAnimationFrame(tick);
  }

  function tick(now) {
    frameId=0;
    const dt=Math.min(60, Math.max(0,now-previousTime));
    if(flight===1 && !anim && !paused && dt<15) { requestFrame(); return; }
    previousTime=now;
    if (!paused) clock+=dt*.001;
    if(flight<1) {
      // Start only once the tab is visible. Resume in place after a tab switch.
      if (began===null) began=now-3200*flight;
      flight=clamp((now-began)/3200);
      $('skip').style.setProperty('--flight',flight);
      if(flight===1) controls();
    }
    if(anim) {
      const f=clamp((now-anim.start)/820);
      focus=mix(anim.from,anim.to,1-(1-f)**4);
      if(f===1) anim=null;
    }
    dx=mix(dx,paused?0:mx,.075);
    dy=mix(dy,paused?0:my,.075);
    const flyIn=smooth(.48,1,flight);
    const appear=smooth(.48,.88,flight);
    space.draw(clock,focus,flight,dx,dy);
    if(appear>.01) {
      tracks.forEach((track,i)=>{
        const distant = .08+flyIn*.92+focus*.44;
        const path=t=>{
          const [x,y]=track(t);
          return [mix(w/2,x,distant),mix(h/2,y,distant)];
        };
        space.trace(path, clock*(.008+i*.003)+.21+i*.364, appear*(.30-i*.047)*(1-focus));
      });
    }
    for(const {el,x,y,d,i,id,globe} of places) {
      const chosen=target===id;
      const drift=Math.sin(clock*.62+i*1.8)*(i===0?2:3);
      const depth=.055+.945*flyIn;
      const distance=chosen ? depth : depth + focus*1.4;
      const tx=mix(w*.5,x,distance)+dx*.26;
      const ty=mix(h*.5,y,distance)+dy*.26+drift;
      const left=chosen?mix(tx,destination.x,focus):tx;
      const top=chosen?mix(ty,destination.y,focus):ty;
      const scale=chosen?mix(depth,destination.d/d,focus):depth+focus*.52;
      el.style.transform='translate3d('+left+'px,'+top+'px,0) translate(-50%,-50%) scale('+scale+')';
      const opacity=appear*(chosen?1:clamp(1-focus*2.5));
      el.style.opacity=opacity;
      if (globe && opacity>.01) {
        const large=chosen && (selected>=0 || focus>.01);
        const pixels=(large ? destination.d : d)*Math.min(2,devicePixelRatio||1);
        globe.draw(clock, Math.min(large ? 640 : 352,Math.ceil(pixels/32)*32));
      }
    }
    if (!paused || flight<1 || anim) requestFrame();
  }

  for (const [id,el] of planets.entries()) {
    el.addEventListener('click',e=>{
      if(e.ctrlKey||e.metaKey||e.altKey||e.shiftKey) return;
      e.preventDefault();
      select(id);
    });
  }
  $('back').onclick=back;
  $('skip').onclick=skip;
  $('replay').onclick=play;
  $('motion').onclick=()=>{paused=!paused;controls();layout();};
  $('next').onclick=()=>step(1);
  $('previous').onclick=()=>step(-1);
  window.addEventListener('popstate',()=>show(current()));
  window.addEventListener('keydown',e=>{
    if (flight<1 && ['Escape',' ','Enter'].includes(e.key) && e.target===document.body) {
      e.preventDefault(); skip(); return;
    }
    if (e.key==='Escape') { if(flight<1) skip(); else back(); }
    if(e.altKey||e.ctrlKey||e.metaKey||flight<1) return;
    if(e.key==='ArrowLeft') step(-1);
    if(e.key==='ArrowRight') step(1);
  });
  window.addEventListener('pointermove',e=>{
    if(e.pointerType==='mouse'){
      mx=(e.clientX/w-.5)*12;
      my=(e.clientY/h-.5)*10;
    }
  });
  window.addEventListener('resize',()=>{
    if (frameId) cancelAnimationFrame(frameId);
    frameId=0;
    previousTime=0;
    layout();
  });
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden) {
      cancelAnimationFrame(frameId);
      frameId=0;
      began=null;
    } else requestFrame();
  });
  reduced.addEventListener('change',()=>{
    paused=reduced.matches;
    if(paused) skip();
    controls(); layout();
  });
  $('count').textContent=digits(count)+(count===1?' PROJECT':' PROJECTS');
  document.documentElement.classList.add('active');
  const id=current();
  show(id,true);
  if(id<0 && !paused) play();
})();
