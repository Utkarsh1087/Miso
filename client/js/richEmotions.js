/**
 * 24 Emotions x 4 Intensities blendshape + posture + reaction-clip mapping,
 * matching Animama's 8 opposing emotion groups while driving VRM 0.x/1.0 expressions.
 */

export const RICH_EMOTION_BASE = {
  neutral: { neutral: 1.0 },
  // Affection
  admiration: { happy: 0.55, surprised: 0.25 },
  caring: { happy: 0.45, relaxed: 0.45 },
  love: { happy: 0.72, relaxed: 0.30 },
  // Esteem
  respect: { relaxed: 0.55, happy: 0.25 },
  confidence: { relaxed: 0.55, happy: 0.35 },
  gratitude: { happy: 0.68, relaxed: 0.35 },
  // Delight
  amusement: { happy: 0.72, relaxed: 0.20 },
  excitement: { happy: 0.80, surprised: 0.38 },
  joy: { happy: 0.92 },
  // Drive
  desire: { relaxed: 0.45, surprised: 0.22, happy: 0.25 },
  curiosity: { surprised: 0.52, happy: 0.18 },
  optimism: { happy: 0.50, relaxed: 0.40 },
  // Alarm
  fear: { surprised: 0.78, sad: 0.32 },
  nervousness: { surprised: 0.38, sad: 0.35 },
  confusion: { surprised: 0.45, angry: 0.18 },
  // Rejection
  anger: { angry: 0.90 },
  annoyance: { angry: 0.55, sad: 0.20 },
  disapproval: { angry: 0.48, relaxed: 0.25 },
  // Revulsion
  disgust: { angry: 0.60, sad: 0.28 },
  embarrassment: { happy: 0.38, surprised: 0.35, relaxed: 0.18 },
  remorse: { sad: 0.65, surprised: 0.15 },
  // Gloom
  disappointment: { sad: 0.62, relaxed: 0.20 },
  grief: { sad: 0.95 },
  sadness: { sad: 0.78 },
};

const INTENSITY_SCALE_4 = { 1: 0.42, 2: 0.68, 3: 0.88, 4: 1.05 };

export function computeRichBlendshapes(richEmotion, richIntensity = 2) {
  const key = (richEmotion || 'neutral').toLowerCase();
  const base = RICH_EMOTION_BASE[key];
  if (!base || key === 'neutral') return { neutral: 1.0 };
  const lvl = Math.max(1, Math.min(4, Number(richIntensity) || 2));
  const scale = INTENSITY_SCALE_4[lvl] || 0.68;
  const out = {};
  for (const [k, v] of Object.entries(base)) {
    out[k] = Math.min(1.0, Math.max(0.0, +(v * scale).toFixed(3)));
  }
  return out;
}

// Auto-selected reaction clip for high-intensity emotions (3 or 4) when no explicit gesture is given
export const EMOTION_REACTION_CLIP = {
  admiration: 'clap-happy',
  caring: 'big-arm-heart',
  love: 'blow-a-kiss',
  respect: 'salute',
  confidence: 'proud-hips',
  gratitude: 'pray-thanks',
  amusement: 'laugh-hold',
  excitement: 'excited-bounce',
  joy: 'excited-bounce',
  desire: 'attentive-lean-in',
  curiosity: 'curious-lean',
  optimism: 'peace-sign',
  fear: 'shocked-recoil',
  nervousness: 'sweat-wipe',
  confusion: 'thinking-chin',
  anger: 'angry-stomp',
  annoyance: 'air-quotes',
  disapproval: 'proud-hips',
  disgust: 'shocked-recoil',
  embarrassment: 'face-cover-blush',
  remorse: 'apology-bow',
  disappointment: 'sad-slump',
  grief: 'sad-slump',
  sadness: 'sad-slump',
};
