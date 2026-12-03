/** Chỉ phân đoạn lượt nói; không suy ra nội dung hoặc dữ kiện mua sắm. */
export type VoiceActivity = {
  noiseFloor: number;
  candidateSince: number | null;
  lastVoiceAt: number | null;
  speechSeen: boolean;
  ended: boolean;
};

export const SPEECH_MIN_MS = 180;
export const SPEECH_SILENCE_MS = 750;

export function initialVoiceActivity(): VoiceActivity {
  return { noiseFloor: 0.004, candidateSince: null, lastVoiceAt: null, speechSeen: false, ended: false };
}

export function advanceVoiceActivity(state: VoiceActivity, rms: number, now: number): VoiceActivity {
  if (state.ended || !Number.isFinite(now) || !Number.isFinite(rms)) return state;
  const level = Math.max(0, Math.min(1, rms));
  const threshold = Math.max(0.015, Math.min(0.08, state.noiseFloor * 3));
  if (level >= threshold) {
    const candidateSince = state.candidateSince ?? now;
    const speechSeen = state.speechSeen || now - candidateSince >= SPEECH_MIN_MS;
    return { ...state, candidateSince, speechSeen, lastVoiceAt: now };
  }
  if (!state.speechSeen) {
    return {
      ...state,
      candidateSince: null,
      noiseFloor: Math.min(0.02, state.noiseFloor * 0.97 + level * 0.03),
    };
  }
  return { ...state, ended: state.lastVoiceAt !== null && now - state.lastVoiceAt >= SPEECH_SILENCE_MS };
}
