// Microphone input gain: the stream passes through a GainNode before voice detection,
// and an AnalyserNode on the boosted signal drives the level meter in the composer menu.
export const MIC_GAIN = { min: 0.5, max: 3, step: 0.25, default: 1 }

export function createMicGain(context, stream, gain) {
  const source = context.createMediaStreamSource(stream)
  const node = context.createGain()
  const analyser = context.createAnalyser()
  const destination = context.createMediaStreamDestination()
  analyser.fftSize = 1024
  node.gain.value = gain
  source.connect(node)
  node.connect(analyser)
  node.connect(destination)
  const samples = new Float32Array(analyser.fftSize)
  return {
    stream: destination.stream,
    setGain(value) { node.gain.setTargetAtTime(value, context.currentTime, 0.02) },
    /** Current loudness after gain: rms and peak, both 0–1 (1 = digital clipping). */
    level() {
      analyser.getFloatTimeDomainData(samples)
      let sum = 0
      let peak = 0
      for (const value of samples) { sum += value * value; peak = Math.max(peak, Math.abs(value)) }
      return { rms: Math.sqrt(sum / samples.length), peak }
    },
    destroy() { for (const part of [source, node, analyser, destination]) try { part.disconnect() } catch { /* already disconnected */ } },
  }
}

/** Meter position 0–100 from rms, on a −60…0 dBFS scale. */
export function meterPercent(rms) {
  if (!(rms > 0)) return 0
  return Math.max(0, Math.min(100, (20 * Math.log10(rms) + 60) / 60 * 100))
}

/** Advice from the loudest recent peak, so quiet gaps between words do not flicker the hint. */
export function levelAdvice(heldPeak) {
  if (heldPeak < 0.01) return { key: 'idle', text: 'Speak to check your level' }
  if (heldPeak >= 0.95) return { key: 'loud', text: 'Too loud — lower the gain' }
  if (heldPeak < 0.1) return { key: 'quiet', text: 'Too quiet — raise the gain' }
  return { key: 'good', text: 'Good level' }
}
