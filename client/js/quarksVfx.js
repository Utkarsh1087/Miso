/**
 * 3D GPU Particle & Avatar/Scene VFX Engine powered by three.quarks.
 * Designed to render cleanly over Electron's ?transparent=true desktop pet
 * without any opaque background or full-screen quad artifacts.
 */
import * as THREE from 'three';
import {
  ApplyForce,
  BatchedRenderer,
  ColorOverLife,
  ColorRange,
  ConeEmitter,
  ConstantColor,
  ConstantValue,
  IntervalValue,
  ParticleSystem,
  PiecewiseBezier,
  Bezier,
  RotationOverLife,
  SizeOverLife,
  SphereEmitter,
} from './vendor/three.quarks.esm.js';

function makeCanvasTexture(drawFn, size = 128) {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  if (ctx) drawFn(ctx, size);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

function createVfxTextures() {
  return {
    sparkle: makeCanvasTexture((ctx, s) => {
      const c = s / 2;
      const g = ctx.createRadialGradient(c, c, 0, c, c, c * 0.45);
      g.addColorStop(0, 'rgba(255,255,255,1)');
      g.addColorStop(0.35, 'rgba(255,255,255,0.8)');
      g.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
      // 4-point anime star cross
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      for (let i = 0; i < 8; i++) {
        const ang = (i * Math.PI) / 4;
        const r = i % 2 === 0 ? s * 0.44 : s * 0.1;
        const x = c + Math.cos(ang) * r;
        const y = c + Math.sin(ang) * r;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.closePath();
      ctx.fill();
    }),
    heart: makeCanvasTexture((ctx, s) => {
      const c = s / 2;
      ctx.translate(c, c * 1.05);
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      const k = s * 0.026;
      for (let t = 0; t <= Math.PI * 2 + 0.05; t += 0.08) {
        const x = 16 * Math.pow(Math.sin(t), 3) * k;
        const y = -(13 * Math.cos(t) - 5 * Math.cos(2 * t) - 2 * Math.cos(3 * t) - Math.cos(4 * t)) * k;
        if (t === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.closePath();
      ctx.fill();
    }),
    glow: makeCanvasTexture((ctx, s) => {
      const c = s / 2;
      const g = ctx.createRadialGradient(c, c, 0, c, c, c);
      g.addColorStop(0, 'rgba(255,255,255,1)');
      g.addColorStop(0.4, 'rgba(255,255,255,0.55)');
      g.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
    }),
    drop: makeCanvasTexture((ctx, s) => {
      const c = s / 2;
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      ctx.moveTo(c, s * 0.12);
      ctx.bezierCurveTo(s * 0.78, s * 0.55, s * 0.72, s * 0.88, c, s * 0.88);
      ctx.bezierCurveTo(s * 0.28, s * 0.88, s * 0.22, s * 0.55, c, s * 0.12);
      ctx.closePath();
      ctx.fill();
    }),
  };
}

// 24 Emotions -> 3D Particle & Avatar Rim/Aura VFX Preset
const EMOTION_QUARKS_PRESETS = {
  neutral: null,
  joy: { tex: 'sparkle', c1: [1.0, 0.92, 0.45, 0.95], c2: [1.0, 0.7, 0.25, 0.0], speed: [0.35, 0.9], gravity: 0.15, size: [0.06, 0.14], rate: 14, rim: 0xffe082, anchor: 'chest' },
  excitement: { tex: 'sparkle', c1: [1.0, 0.75, 0.2, 1.0], c2: [1.0, 0.35, 0.65, 0.0], speed: [0.6, 1.4], gravity: 0.25, size: [0.07, 0.16], rate: 20, rim: 0xffb74d, anchor: 'chest' },
  amusement: { tex: 'sparkle', c1: [1.0, 0.95, 0.6, 0.9], c2: [0.65, 0.95, 1.0, 0.0], speed: [0.3, 0.75], gravity: 0.1, size: [0.05, 0.12], rate: 12, rim: 0xfff59d, anchor: 'head' },
  love: { tex: 'heart', c1: [1.0, 0.45, 0.68, 0.95], c2: [1.0, 0.75, 0.85, 0.0], speed: [0.22, 0.55], gravity: 0.18, size: [0.07, 0.15], rate: 12, rim: 0xff80ab, anchor: 'head' },
  caring: { tex: 'heart', c1: [1.0, 0.65, 0.78, 0.9], c2: [1.0, 0.88, 0.92, 0.0], speed: [0.18, 0.42], gravity: 0.12, size: [0.05, 0.12], rate: 9, rim: 0xf48fb1, anchor: 'chest' },
  admiration: { tex: 'sparkle', c1: [1.0, 0.82, 0.95, 0.95], c2: [0.75, 0.65, 1.0, 0.0], speed: [0.25, 0.6], gravity: 0.14, size: [0.06, 0.14], rate: 13, rim: 0xf8bbd0, anchor: 'head' },
  respect: { tex: 'glow', c1: [0.8, 0.9, 1.0, 0.8], c2: [0.6, 0.75, 1.0, 0.0], speed: [0.15, 0.35], gravity: 0.1, size: [0.05, 0.11], rate: 8, rim: 0x90caf9, anchor: 'chest' },
  confidence: { tex: 'sparkle', c1: [0.95, 0.78, 1.0, 0.95], c2: [0.55, 0.85, 1.0, 0.0], speed: [0.35, 0.75], gravity: 0.08, size: [0.06, 0.13], rate: 12, rim: 0xce93d8, anchor: 'chest' },
  gratitude: { tex: 'sparkle', c1: [1.0, 0.92, 0.72, 0.95], c2: [1.0, 0.75, 0.82, 0.0], speed: [0.2, 0.5], gravity: 0.16, size: [0.05, 0.12], rate: 11, rim: 0xffe0b2, anchor: 'chest' },
  desire: { tex: 'heart', c1: [1.0, 0.35, 0.55, 0.95], c2: [0.9, 0.2, 0.6, 0.0], speed: [0.2, 0.45], gravity: 0.15, size: [0.06, 0.13], rate: 10, rim: 0xff4081, anchor: 'head' },
  curiosity: { tex: 'sparkle', c1: [0.5, 0.92, 1.0, 0.9], c2: [0.75, 0.65, 1.0, 0.0], speed: [0.25, 0.55], gravity: 0.08, size: [0.05, 0.11], rate: 10, rim: 0x80deea, anchor: 'head' },
  optimism: { tex: 'glow', c1: [0.75, 1.0, 0.82, 0.85], c2: [1.0, 0.95, 0.65, 0.0], speed: [0.18, 0.4], gravity: 0.1, size: [0.05, 0.11], rate: 9, rim: 0xa5d6a7, anchor: 'chest' },
  fear: { tex: 'drop', c1: [0.7, 0.88, 1.0, 0.9], c2: [0.5, 0.7, 0.95, 0.0], speed: [0.35, 0.8], gravity: -0.45, size: [0.05, 0.1], rate: 13, rim: 0x81d4fa, anchor: 'head' },
  nervousness: { tex: 'drop', c1: [0.75, 0.92, 1.0, 0.85], c2: [0.6, 0.8, 1.0, 0.0], speed: [0.2, 0.5], gravity: -0.35, size: [0.04, 0.09], rate: 9, rim: 0xb3e5fc, anchor: 'head' },
  confusion: { tex: 'glow', c1: [0.85, 0.78, 1.0, 0.85], c2: [0.6, 0.85, 1.0, 0.0], speed: [0.2, 0.45], gravity: 0.02, size: [0.05, 0.1], rate: 9, rim: 0xb39ddb, anchor: 'head' },
  anger: { tex: 'glow', c1: [1.0, 0.32, 0.18, 1.0], c2: [1.0, 0.75, 0.15, 0.0], speed: [0.55, 1.2], gravity: 0.55, size: [0.07, 0.16], rate: 18, rim: 0xff5252, anchor: 'chest' },
  annoyance: { tex: 'glow', c1: [1.0, 0.52, 0.28, 0.85], c2: [1.0, 0.35, 0.2, 0.0], speed: [0.25, 0.6], gravity: 0.25, size: [0.05, 0.11], rate: 10, rim: 0xff8a65, anchor: 'head' },
  disapproval: { tex: 'glow', c1: [0.78, 0.45, 0.88, 0.8], c2: [0.45, 0.3, 0.6, 0.0], speed: [0.18, 0.4], gravity: -0.1, size: [0.05, 0.1], rate: 8, rim: 0xab47bc, anchor: 'head' },
  disgust: { tex: 'glow', c1: [0.65, 0.9, 0.45, 0.8], c2: [0.4, 0.6, 0.3, 0.0], speed: [0.2, 0.45], gravity: -0.15, size: [0.05, 0.11], rate: 8, rim: 0x9ccc65, anchor: 'head' },
  embarrassment: { tex: 'heart', c1: [1.0, 0.55, 0.72, 0.85], c2: [1.0, 0.8, 0.88, 0.0], speed: [0.22, 0.5], gravity: 0.12, size: [0.05, 0.1], rate: 11, rim: 0xff80ab, anchor: 'head' },
  remorse: { tex: 'drop', c1: [0.65, 0.75, 0.95, 0.8], c2: [0.45, 0.55, 0.8, 0.0], speed: [0.15, 0.35], gravity: -0.35, size: [0.04, 0.09], rate: 8, rim: 0x90a4ae, anchor: 'head' },
  disappointment: { tex: 'drop', c1: [0.55, 0.7, 0.95, 0.8], c2: [0.35, 0.45, 0.75, 0.0], speed: [0.15, 0.35], gravity: -0.4, size: [0.04, 0.09], rate: 9, rim: 0x7986cb, anchor: 'head' },
  grief: { tex: 'drop', c1: [0.48, 0.68, 1.0, 0.92], c2: [0.25, 0.4, 0.8, 0.0], speed: [0.2, 0.45], gravity: -0.65, size: [0.05, 0.11], rate: 16, rim: 0x5c6bc0, anchor: 'head' },
  sadness: { tex: 'drop', c1: [0.58, 0.76, 1.0, 0.85], c2: [0.35, 0.5, 0.85, 0.0], speed: [0.16, 0.38], gravity: -0.5, size: [0.04, 0.1], rate: 11, rim: 0x64b5f6, anchor: 'head' },
};

export class QuarksVfxController {
  constructor(scene, vrm) {
    this.scene = scene;
    this.vrm = vrm;
    this.batchRenderer = new BatchedRenderer();
    this.scene.add(this.batchRenderer);
    this.textures = createVfxTextures();
    this.activeSystems = [];
    this.expiresAt = 0;

    // Subtle avatar rim/aura accent light (never affects transparent background)
    this.auraLight = new THREE.PointLight(0xffffff, 0, 2.6, 2.0);
    this.auraLight.position.set(0, 1.35, -0.45);
    this.scene.add(this.auraLight);
    this._targetLightIntensity = 0;
  }

  _getAnchorPosition(anchorName) {
    const out = new THREE.Vector3(0, 1.25, 0);
    if (!this.vrm || !this.vrm.humanoid) return out;
    const boneName = anchorName === 'head' ? 'head' : 'chest';
    const bone = this.vrm.humanoid.getNormalizedBoneNode(boneName) || this.vrm.humanoid.getNormalizedBoneNode('hips');
    if (bone) {
      bone.getWorldPosition(out);
      if (anchorName === 'head') out.y += 0.14;
    }
    return out;
  }

  clear() {
    for (const sys of this.activeSystems) {
      try {
        this.batchRenderer.deleteSystem(sys);
        if (sys.emitter && sys.emitter.parent) {
          sys.emitter.parent.remove(sys.emitter);
        }
      } catch (_) {}
    }
    this.activeSystems = [];
    this._targetLightIntensity = 0;
  }

  triggerEmotion(richEmotion, richIntensity = 2, durationSec = 2.6) {
    const key = (richEmotion || 'neutral').toLowerCase();
    const preset = EMOTION_QUARKS_PRESETS[key];
    this.clear();
    if (!preset) return;

    const lvl = Math.max(1, Math.min(4, Number(richIntensity) || 2));
    const intensityScale = [0, 0.55, 0.9, 1.35, 1.85][lvl];
    const tex = this.textures[preset.tex] || this.textures.sparkle;
    const anchorPos = this._getAnchorPosition(preset.anchor);

    const ps = new ParticleSystem({
      duration: durationSec,
      looping: false,
      startLife: new IntervalValue(0.85, 1.55),
      startSpeed: new IntervalValue(preset.speed[0] * intensityScale, preset.speed[1] * intensityScale),
      startSize: new IntervalValue(preset.size[0] * (0.8 + lvl * 0.15), preset.size[1] * (0.8 + lvl * 0.15)),
      startColor: new ConstantColor(new THREE.Vector4(...preset.c1)),
      worldSpace: true,
      maxParticle: 180,
      emissionOverTime: new ConstantValue(preset.rate * intensityScale),
      shape: new SphereEmitter({ radius: 0.34, thickness: 0.6 }),
      material: new THREE.MeshBasicMaterial({
        map: tex,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        side: THREE.DoubleSide,
      }),
      renderOrder: 12,
    });

    ps.addBehavior(
      new ColorOverLife(
        new ColorRange(new THREE.Vector4(...preset.c1), new THREE.Vector4(...preset.c2))
      )
    );
    ps.addBehavior(
      new SizeOverLife(
        new PiecewiseBezier([[new Bezier(0.4, 1.1, 0.9, 0.0), 0]])
      )
    );
    if (preset.tex === 'sparkle') {
      ps.addBehavior(new RotationOverLife(new IntervalValue(-2.5, 2.5)));
    }
    if (preset.gravity !== 0) {
      ps.addBehavior(new ApplyForce(new THREE.Vector3(0, 1, 0), new ConstantValue(preset.gravity)));
    }

    ps.emitter.position.copy(anchorPos);
    this.scene.add(ps.emitter);
    this.batchRenderer.addSystem(ps);
    this.activeSystems.push(ps);

    // At intensity 3-4, add a dramatic burst ring/cone from chest
    if (lvl >= 3) {
      const burst = new ParticleSystem({
        duration: 1.1,
        looping: false,
        startLife: new IntervalValue(0.55, 0.95),
        startSpeed: new IntervalValue(0.9 * intensityScale, 1.6 * intensityScale),
        startSize: new IntervalValue(0.05, 0.12),
        startColor: new ConstantColor(new THREE.Vector4(...preset.c1)),
        worldSpace: true,
        maxParticle: 80,
        emissionOverTime: new ConstantValue(0),
        emissionBursts: [{ time: 0, count: new ConstantValue(lvl === 4 ? 28 : 16), cycle: 1, interval: 0.01, probability: 1 }],
        shape: new ConeEmitter({ radius: 0.18, angle: Math.PI * 0.48, thickness: 1 }),
        material: new THREE.MeshBasicMaterial({
          map: this.textures.sparkle,
          transparent: true,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
          side: THREE.DoubleSide,
        }),
        renderOrder: 13,
      });
      burst.addBehavior(new ColorOverLife(new ColorRange(new THREE.Vector4(...preset.c1), new THREE.Vector4(...preset.c2))));
      burst.emitter.position.copy(this._getAnchorPosition('chest'));
      burst.emitter.rotation.x = -Math.PI / 2;
      this.scene.add(burst.emitter);
      this.batchRenderer.addSystem(burst);
      this.activeSystems.push(burst);
    }

    this.auraLight.color.setHex(preset.rim);
    this._targetLightIntensity = 0.45 * intensityScale;
    this.expiresAt = performance.now() + durationSec * 1000 + 800;
  }

  update(dt, nowMs) {
    if (this.activeSystems.length > 0 && nowMs > this.expiresAt) {
      this.clear();
    }
    if (this.vrm) {
      const p = this._getAnchorPosition('chest');
      this.auraLight.position.set(p.x, p.y + 0.15, p.z - 0.45);
    }
    const desired = nowMs < this.expiresAt ? this._targetLightIntensity : 0;
    this.auraLight.intensity += (desired - this.auraLight.intensity) * Math.min(1, dt * 6);
    this.batchRenderer.update(dt);
  }
}
