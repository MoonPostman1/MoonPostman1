// Spin the spherical surface under a stationary atmosphere and foreground rings.
// Obliquity on screen, inclination toward us (radians), signed seconds per turn.
const rotationAxes = {
  pearl: [-.27, .190, 18],   tide: [.43, .14, 24],
  lilac: [.36, .280, -21],   ocean: [-.55, -.09, 30],
  dune:  [-.11, .12, 25],    ember: [.18, -.18, 22],
  frost: [-.32, .03, 28]
};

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
    this.params = rotationAxes[name];
    this.canvas = document.createElement('canvas');
    this.context = this.canvas.getContext('2d');
    this.map = new Image();
    this.map.src = 'art/' + name + '-map.webp';
    const light = new Image();
    light.src = 'art/' + name + '-light.webp';
    // Keep the original art visible while both layers load, or on failure.
    Promise.all([this.map.decode(), light.decode()]).then(() => {
      if (!this.context) return;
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
    const width = Math.min(this.map.naturalWidth, 2 ** Math.ceil(Math.log2(3 * size)));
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
