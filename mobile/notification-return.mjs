const DEFAULT_TTL_MS = 10 * 60 * 1000

function subject (value) {
  return String(value || 'your task')
    .replace(/^[\s\p{P}]+/u, '')
    .replace(/^(?:review|check|find|research|look up|summarize|analyse|analyze)\s+/i, '')
    .replace(/[.!?]+$/, '').trim().toLowerCase() || 'your task'
}

export function notificationCopy (frame) {
  const task = subject(frame?.title || frame?.taskTitle)
  const body = String(frame?.announcement || frame?.preview || frame?.detail || '').trim() || 'I have an update for you.'
  if (frame?.type === 'task_needs_input') return { title: `I need you on ${task}.`, body }
  if (frame?.type === 'task_failed' || frame?.state === 'failed') return { title: `I hit a snag on ${task}.`, body }
  return { title: `I found something on ${task}.`, body }
}

export function announcementPrompt (text) {
  return `Read this update in full from the beginning, naturally and without mentioning these instructions: ${String(text || '')}`
}

export function taskSatellitePose ({ index, elapsedMs, speedSeconds, size, seed = null }) {
  const visualSeed = seed == null ? Math.imul(index + 1, 2654435761) >>> 0 : Number(seed) >>> 0
  const unit = (shift) => ((visualSeed >>> shift) & 0xff) / 255
  const phase = unit(0) * Math.PI * 2 + (elapsedMs / 1000) * (Math.PI * 2 / speedSeconds)
  const radiusX = 112 + unit(8) * 38
  const radiusY = 46 + unit(16) * 48
  const tilt = -52 + unit(24) * 104
  const altitude = -22 + unit(4) * 44
  const x0 = Math.cos(phase) * radiusX
  const y0 = Math.sin(phase) * radiusY
  const tiltRadians = tilt * Math.PI / 180
  const y = altitude + y0 * Math.cos(tiltRadians)
  const z = y0 * Math.sin(tiltRadians)
  return {
    x: x0,
    y,
    z,
    altitude,
    tilt,
    radiusX,
    radiusY,
    scale: Math.max(0.58, Math.min(1.4, 0.9 + z / 180 + size / 80))
  }
}

export function notificationEventFromFrame (frame, { now = Date.now(), ttlMs = DEFAULT_TTL_MS, uuid = () => crypto.randomUUID() } = {}) {
  const sourceLane = typeof frame?.lane === 'string' ? frame.lane : null
  if (!sourceLane) return null
  const createdAt = Number.isFinite(frame?.timestamp) ? frame.timestamp : now
  return {
    id: String(frame?.eventId || `${frame.type || 'task'}:${frame.id || uuid()}:${createdAt}`),
    sourceLane,
    announcement: String(frame?.announcement || ''),
    createdAt,
    expiresAt: Number.isFinite(frame?.expiresAt) ? frame.expiresAt : createdAt + ttlMs
  }
}

export function encodeNotificationPayload (payload) {
  const bytes = new TextEncoder().encode(JSON.stringify(payload))
  let binary = ''
  for (let index = 0; index < bytes.length; index += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(index, index + 0x8000))
  }
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/g, '')
}

export function decodeNotificationPayload (value) {
  if (!value) return null
  try {
    const padded = String(value).replace(/-/g, '+').replace(/_/g, '/')
    const binary = atob(padded + '='.repeat((4 - padded.length % 4) % 4))
    return JSON.parse(new TextDecoder().decode(Uint8Array.from(binary, (character) => character.charCodeAt(0))))
  } catch {
    return null
  }
}

export function notificationRoutingId (message) {
  const id = String(message?.id || '')
  return /^[A-Za-z0-9._:-]{1,128}$/.test(id) ? id : null
}

export function createNotificationDeliveryProtocol ({ store, now = Date.now }) {
  async function cleanup () {
    let removed = 0
    for (const [id, message] of await store.entries()) {
      if (Number(message?.expiresAt || 0) > now()) continue
      if (await store.delete(id)) removed += 1
    }
    return removed
  }

  return {
    async persist (message) {
      const id = notificationRoutingId(message)
      if (!id || Number(message?.expiresAt || 0) <= now()) return null
      await cleanup()
      await store.put(id, message)
      return id
    },
    async request (eventId) {
      const id = notificationRoutingId({ id: eventId })
      if (!id) return null
      const message = await store.get(id)
      if (!message) return null
      if (Number(message.expiresAt || 0) <= now()) {
        await store.delete(id)
        return null
      }
      return message
    },
    async ack (eventId) {
      const id = notificationRoutingId({ id: eventId })
      return id ? store.delete(id) : false
    },
    cleanup
  }
}

export function applyNotificationOpen (event, { switchLane, assignAnnouncement, connectVoice }) {
  if (!event?.lane?.id || !event.id) return false
  switchLane(event.lane.id, event.lane.name)
  assignAnnouncement({ id: event.id, text: event.text, spoken: false, expiresAt: event.expiresAt })
  connectVoice?.()
  return true
}

export function consumeNotificationEvent (message, { lanes, consumedIds, now = Date.now() } = {}) {
  if (!message || message.type !== 'notification-open') return null
  const id = String(message.id || '')
  const sourceLane = String(message.sourceLane || '')
  const expiresAt = Number(message.expiresAt || 0)
  if (!id || !sourceLane || !Number.isFinite(expiresAt) || expiresAt <= now) return null
  if (consumedIds?.has(id)) return null
  const lane = lanes?.find((item) => item.id === sourceLane)
  if (!lane) return null
  consumedIds?.add(id)
  return {
    id,
    lane,
    text: String(message.announcement || ''),
    createdAt: Number(message.createdAt || now),
    expiresAt
  }
}

export function nextAnnouncementState (current, event, { now = Date.now() } = {}) {
  if ((event === 'display' || event === 'speak') && Number(current?.expiresAt || 0) <= now) return null
  if (event === 'spoken' || event === 'end' || event === 'lane-change' || event === 'reconnect-exhausted' || event === 'error' || event === 'pagehide' || event === 'privacy-boundary') return null
  return current
}

export function audioAuthorizationEstablished ({ resumed, track }) {
  return resumed === true && track?.readyState === 'live' && !track.muted
}
