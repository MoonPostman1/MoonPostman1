// Spin the spherical surface under a stationary atmosphere and foreground rings.
// Obliquity on screen, inclination toward us (radians), signed seconds per turn.
const rotationAxes = {
  pearl: [-.27, .190, 18],   tide: [.43, .14, 24],
  lilac: [.36, .280, -21],   ocean: [-.55, -.09, 30],
  dune:  [-.34, .32, 28],    ember: [.18, -.18, 22],
  frost: [-.32, .03, 28],    rift:  [.32,-.10,19],
  jade:  [-.21,.30,30],      storm: [.23,.12,-24],
  ruby:  [-.43,-.19,21],     luna:  [-.28,.16,55]
};

// For future repositories a stable numeric id controls terrain, not just tint.
// Sample periodic noise along longitude so the texture closes at the meridian.
function seededPlanet(seed) {
  let state = (seed ^ 0x5f38d5c3) >>> 0;
  const rand = () => (state = Math.imul(1664525,state) + 1013904223 >>> 0) / 4294967296;
  const roll = rand()*1.8-.9, tilt = rand()*.7-.35;
  const period = (rand()>.5?1:-1)*(16+rand()*21);
  const hue = Math.floor(rand()*360), family = Math.floor(rand()*4);
  const phase = rand()*TAU, wave = 2+Math.floor(rand()*5), rings = 12+rand()*45;
  const frequency = 6+Math.floor(rand()*9);
  const layers = Array.from({length:7},(_,i) => {
    const n = frequency << i;
    const grid = Float32Array.from({length:n*(n/2+1)}, () => rand()-.5);
    return (x,y) => {
      const u = x*n, v = y*n/2;
      const a = Math.floor(u), b = Math.floor(v)*n;
      const s = smooth(0,1,u-a), t = smooth(0,1,v-Math.floor(v));
      const r = (a+1)%n;
      return mix(mix(grid[b+a],grid[b+r],s),mix(grid[b+n+a],grid[b+n+r],s),t);
    };
  });
  function texture() {
    const canvas = document.createElement('canvas');
    canvas.width=1024; canvas.height=512;
    const ctx=canvas.getContext('2d'), image=ctx.createImageData(1024,512);
    const colors = ctx.createLinearGradient(0,0,256,0);
    for (const [t,delta,s,l] of [[0,35,57,13],[.42,0,68,35],[.6,0,65,55],[.78,37,60,70],[1,63,64,95]]) {
      colors.addColorStop(t,'hsl('+ (hue+delta) +' '+s+'% '+l+'%)');
    }
    ctx.fillStyle=colors; ctx.fillRect(0,0,256,1);
    const palette=new Uint32Array(ctx.getImageData(0,0,256,1).data.buffer);
    const data=new Uint32Array(image.data.buffer);
    for (let j=0;j<512;j++) {
      const v=(j+.5)/512;
      for (let i=0;i<1024;i++) {
        const u=i/1024;
        let n=0;
        for (let k=0, a=1;k<layers.length;k++,a*=.6) n+=layers[k](u,v)*a;
        const ripple=Math.sin(u*TAU*wave+v*19+phase);
        const stripe=Math.sin(v*rings*2 + 1.35*n + ripple*.5);
        const sample = [
          .55+.28*stripe+.35*n, .17+.6*smooth(-.18,.12,n)+.31*n,
          .28+.3*n+.64*Math.exp(-Math.abs(n+.1*ripple)*12), .55+n*.83+.06*stripe
        ][family];
        data[j*1024+i]=palette[Math.floor(clamp(sample)*255)];
      }
    }
    ctx.putImageData(image,0,0);
    return canvas;
  }
  return {params:[roll,tilt,period], hue, family, texture};
}

// Convert the front hemisphere to equirectangular coordinates once per size.
// Pack each row index and fractional longitude together for the animation loop.
function sphereUV(size, width, roll, tilt) {
  const uv = new Uint32Array(size * size);
  const c = Math.cos(roll), s = Math.sin(roll);
  const ct = Math.cos(tilt), st = Math.sin(tilt);
  for (let j = 0; j < size; j++) {
    const y = (j + .5) * 2 / size - 1;
    for (let i = 0; i < size; i++) {
      const x = (i + .5) * 2 / size - 1;
      const r2 = x*x + y*y;
      if (r2 > 1) continue;
      const z = Math.sqrt(1 - r2);
      const u = x*c + y*s, v = y*c - x*s;
      const lon = .5 + Math.atan2(u, z*ct + v*st) / TAU;
      const lat = .5 + Math.asin(v*ct - z*st) / Math.PI;
      const row = Math.min(width/2 - 1, Math.floor(lat * width/2));
      uv[j*size+i] = row * width * 256 + Math.floor(lon * width * 256);
    }
  }
  return uv;
}

class Globe {
  constructor(el, name, redraw) {
    const generated = name === 'nova' && seededPlanet(Number(el.closest('[data-id]').dataset.id));
    this.params = generated ? generated.params : rotationAxes[name];
    this.canvas = document.createElement('canvas');
    this.context = this.canvas.getContext('2d');
    if (!generated) {
      this.map = new Image();
      this.map.src = 'art/' + name + '-map.webp';
    }
    const light = new Image();
    light.src = 'art/' + name + '-light.webp';
    // Keep the original art visible while both layers load, or on failure.
    Promise.all([generated ? null : this.map.decode(), light.decode()]).then(() => {
      if (!this.context) return;
      if (generated) this.map=generated.texture();
      this.layer = document.createElement('span');
      this.layer.className = 'globe';
      this.layer.setAttribute('aria-hidden', 'true');
      this.layer.style.setProperty('--light', 'url("' + light.src + '")');
      this.layer.append(this.canvas);
      this.el = el;
      redraw();
    }).catch(() => { /* The poster remains a working project link. */ });
  }

  resize(size) {
    const [roll, tilt] = this.params;
    // Prefilter for small discs. All map widths are powers of two.
    const width = Math.min(this.map.naturalWidth || this.map.width, 2 ** Math.ceil(Math.log2(3 * size)));
    this.uv = sphereUV(size, width, roll, tilt);
    if (width !== this.width) this.readMap(width);
    this.canvas.width = this.canvas.height = size;
    this.frame = this.context.createImageData(size, size);
    this.last = null;
  }

  readMap(width) {
    const buffer = document.createElement('canvas');
    buffer.width = width;
    buffer.height = width/2;
    const ctx = buffer.getContext('2d', {willReadFrequently:true});
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(this.map, 0, 0, width, width/2);
    this.pixels = ctx.getImageData(0, 0, width, width/2).data;
    this.width = width;
  }

  draw(clock, size) {
    if (!this.layer) return;
    if (!this.frame || this.frame.width !== size) {
      try {
        this.resize(size);
      } catch (error) {
        // A local file or strict privacy policy can block canvas pixel reads.
        if (error.name !== 'SecurityError') throw error;
        this.layer.remove();
        this.layer = null;
        return;
      }
    }
    const {width, pixels, uv, frame} = this;
    const offset = Math.round(clock / this.params[2] * width * 256);
    if (offset === this.last) return;
    this.last = offset;
    const out = frame.data, mask = width - 1;
    // Linear sampling along longitude, including the seam at the meridian.
    for (let i = 0; i < uv.length; i++) {
      const cell = uv[i];
      if (!cell) continue;
      const row = (cell >>> 8) & ~mask;
      const col = cell - offset;
      const weight = col & 255;
      const a = (row + ((col >> 8) & mask)) * 4;
      const b = (row + (((col >> 8) + 1) & mask)) * 4;
      for (let k = 0; k < 3; k++) {
        out[i*4+k] = pixels[a+k] + (((pixels[b+k] - pixels[a+k]) * weight) >> 8);
      }
      out[i*4+3] = 255;
    }
    this.context.putImageData(frame, 0, 0);
    if (!this.layer.isConnected) this.el.querySelector('img').after(this.layer);
  }
}
