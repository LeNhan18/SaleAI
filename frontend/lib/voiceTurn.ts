/** Snapshot phiên mua sắm để kết quả giọng nói cũ không ghi đè thao tác mới. */
export type VoiceTurnContext = {
  version: number;
  intent: object | null;
  busy: boolean;
  speaking: boolean;
};

export function voiceContextIsCurrent(snapshot: VoiceTurnContext, current: VoiceTurnContext): boolean {
  return snapshot.version === current.version && snapshot.intent === current.intent
    && !snapshot.busy && !snapshot.speaking && !current.busy && !current.speaking;
}

export async function guardVoiceResult<T>(
  pending: Promise<T>, snapshot: VoiceTurnContext, readCurrent: () => VoiceTurnContext,
): Promise<T | null> {
  try {
    const result = await pending;
    return voiceContextIsCurrent(snapshot, readCurrent()) ? result : null;
  } catch (error) {
    // Lỗi của lượt cũ cũng không được dừng thao tác mới của người dùng.
    if (!voiceContextIsCurrent(snapshot, readCurrent())) return null;
    throw error;
  }
}
