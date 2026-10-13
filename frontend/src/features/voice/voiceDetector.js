// Load the model only when the learner starts a voice conversation.
export async function createVoiceDetector({ stream, audioContext, ...callbacks }) {
  const { MicVAD } = await import('@ricky0123/vad-web')
  const assets = `${import.meta.env.BASE_URL}vad/`
  let frameTiming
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
    redemptionMs: 800,
    preSpeechPadMs: 300,
    minSpeechMs: 400,
    submitUserSpeechOnPause: false,
    ...callbacks,
    onFrameProcessed: (probabilities, frame) => callbacks.onFrameProcessed?.(probabilities, frame, frameTiming),
    // Pausing detection must not stop/reacquire the microphone between replies.
    pauseStream: async () => {},
    resumeStream: async () => stream,
  })
  let destroyed = false
  let inputSuppressed = false
  let desiredSuppression = false
  let processing = false
  let inFlight = Promise.resolve()
  const processFrame = vad.processFrame
  vad.processFrame = async frame => {
    // Worklet callbacks can overlap on slower devices. Bound inference to one
    // frame and drain it before resetting a segment or releasing the model.
    if (destroyed || inputSuppressed || processing) return
    processing = true
    const end = performance.now()
    frameTiming = { start: end - frame.length / 16000 * 1000, end }
    inFlight = Promise.resolve().then(() => processFrame(frame))
    try { await inFlight } finally { processing = false }
  }
  let operations = Promise.resolve()
  function setSuppressed(suppressed) {
    desiredSuppression = suppressed
    if (suppressed) inputSuppressed = true
    // Serialize pause/resume/destroy: a delayed pause must not disconnect a
    // freshly resumed input. pause() also discards the buffered speech segment.
    operations = operations.catch(() => {}).then(async () => {
      if (destroyed) return
      if (suppressed) {
        await inFlight.catch(() => {})
        await vad.pause()
      } else {
        await vad.start()
        if (!desiredSuppression) inputSuppressed = false
      }
    })
    return operations
  }
  async function destroy() {
    if (destroyed) return
    destroyed = true
    await operations.catch(() => {})
    await inFlight.catch(() => {})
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
