// Load the model only when the learner starts a voice conversation.
export async function createVoiceDetector({ stream, audioContext, ...callbacks }) {
  const { MicVAD } = await import('@ricky0123/vad-web')
  const assets = `${import.meta.env.BASE_URL}vad/`
  const vad = await MicVAD.new({
    model: 'v5',
    baseAssetPath: assets,
    onnxWASMBasePath: assets,
    ortConfig: ort => {
      ort.env.logLevel = 'error'
      // Works without cross-origin isolation or SharedArrayBuffer.
      ort.env.wasm.numThreads = 1
      ort.env.wasm.proxy = false
    },
    audioContext,
    startOnLoad: false,
    getStream: async () => stream,
    positiveSpeechThreshold: 0.5,
    negativeSpeechThreshold: 0.35,
    redemptionMs: 1200,
    preSpeechPadMs: 300,
    minSpeechMs: 400,
    submitUserSpeechOnPause: false,
    ...callbacks,
    // Pausing detection must not stop/reacquire the microphone between replies.
    pauseStream: async () => {},
    resumeStream: async () => stream,
  })
  let destroyed = false
  let operations = Promise.resolve()
  function setSuppressed(suppressed) {
    // Serialize pause/resume/destroy: a delayed pause must not disconnect a
    // freshly resumed input. pause() also discards the buffered speech segment.
    operations = operations.catch(() => {}).then(async () => {
      if (destroyed) return
      if (suppressed) await vad.pause()
      else await vad.start()
    })
    return operations
  }
  async function destroy() {
    if (destroyed) return
    destroyed = true
    await operations.catch(() => {})
    try { await vad.destroy() } catch {
      // In pinned vad-web 0.0.31, destroy() requires initialized audio nodes.
      // A failed/cancelled worklet startup still owns an ONNX session.
      stream.getTracks().forEach(track => track.stop())
      await vad.model.release()
    } finally {
      stream.getTracks().forEach(track => track.stop())
    }
  }
  try {
    await vad.start()
    return { destroy, setSuppressed }
  } catch (error) {
    await destroy().catch(() => {})
    throw error
  }
}
