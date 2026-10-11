export const PROTOCOL_VERSION = 1
export const HEADER_SIZE = 38

function uuidBytes(id) {
  const hex = id.replaceAll('-', '')
  if (!/^[a-f0-9]{32}$/i.test(hex)) throw new Error('Invalid audio stream ID.')
  return Uint8Array.from(hex.match(/../g), byte => Number.parseInt(byte, 16))
}

export function encodeRecording(captureId, recording) {
  const frame = new ArrayBuffer(HEADER_SIZE + recording.byteLength)
  const view = new DataView(frame)
  view.setUint8(0, PROTOCOL_VERSION)
  view.setUint8(1, 2)
  new Uint8Array(frame, 2, 16).set(uuidBytes(captureId))
  view.setBigUint64(18, 0n)
  view.setBigUint64(26, 0n)
  view.setUint32(34, recording.byteLength)
  new Uint8Array(frame, HEADER_SIZE).set(new Uint8Array(recording))
  return frame
}

export function decodeReply(frame) {
  if (frame.byteLength < HEADER_SIZE) throw new Error('Incomplete audio frame.')
  const view = new DataView(frame)
  if (view.getUint8(0) !== PROTOCOL_VERSION || view.getUint8(1) !== 3) throw new Error('Unsupported audio frame.')
  const length = view.getUint32(34)
  if (length !== frame.byteLength - HEADER_SIZE || length % 2) throw new Error('Invalid PCM payload.')
  const hex = Array.from(new Uint8Array(frame, 2, 16), byte => byte.toString(16).padStart(2, '0')).join('')
  const turnId = `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
  return { turnId, seq: Number(view.getBigUint64(18)), pcm: frame.slice(HEADER_SIZE) }
}

export function pcmWav(chunks, sampleRate) {
  const length = chunks.reduce((sum, chunk) => sum + chunk.byteLength, 0)
  const buffer = new ArrayBuffer(44 + length)
  const view = new DataView(buffer)
  const label = (offset, value) => [...value].forEach((char, i) => view.setUint8(offset + i, char.charCodeAt(0)))
  label(0, 'RIFF'); view.setUint32(4, 36 + length, true); label(8, 'WAVE')
  label(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true)
  view.setUint16(22, 1, true); view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true)
  label(36, 'data'); view.setUint32(40, length, true)
  let offset = 44
  for (const chunk of chunks) {
    new Uint8Array(buffer, offset, chunk.byteLength).set(new Uint8Array(chunk))
    offset += chunk.byteLength
  }
  return new Blob([buffer], { type: 'audio/wav' })
}

export function speechWav(samples) {
  const pcm = new ArrayBuffer(samples.length * 2)
  const view = new DataView(pcm)
  for (let i = 0; i < samples.length; i++) {
    const value = Math.max(-1, Math.min(1, samples[i]))
    view.setInt16(i * 2, Math.round(value * (value < 0 ? 32768 : 32767)), true)
  }
  return pcmWav([pcm], 16000)
}
