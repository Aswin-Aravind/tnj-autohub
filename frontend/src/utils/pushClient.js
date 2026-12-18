import apiClient from '../api/client'

export function isPushSupported() {
  return (
    typeof window !== 'undefined' &&
    'serviceWorker' in navigator &&
    'PushManager' in window &&
    'Notification' in window
  )
}

function urlBase64ToUint8Array(base64String) {
  const cleaned = String(base64String || '')
    .trim()
    .replace(/^[<"']+|[>"']+$/g, '')
    .replace(/\s+/g, '')
  const padding = '='.repeat((4 - (cleaned.length % 4)) % 4)
  const base64 = (cleaned + padding).replace(/-/g, '+').replace(/_/g, '/')
  if (!base64 || !/^[A-Za-z0-9+/=]+$/.test(base64)) {
    throw new Error(
      'Invalid VAPID_PUBLIC_KEY in backend/.env. Paste only the key without < > brackets or spaces.'
    )
  }
  const rawData = window.atob(base64)
  const outputArray = new Uint8Array(rawData.length)
  for (let i = 0; i < rawData.length; i += 1) {
    outputArray[i] = rawData.charCodeAt(i)
  }
  return outputArray
}

export async function registerPushServiceWorker() {
  if (!isPushSupported()) return null
  return navigator.serviceWorker.register('/sw.js')
}

export async function getBrowserPushSubscription() {
  if (!isPushSupported()) return null
  const reg = await registerPushServiceWorker()
  if (!reg) return null
  return reg.pushManager.getSubscription()
}

export async function enablePhoneAlerts({
  notificationMode = 'ALL_STAGES',
  branchScope = 'HQ_ONLY',
  deviceLabel = '',
}) {
  if (!isPushSupported()) {
    throw new Error(
      'Web Push is not supported in this browser. On iPhone Safari: tap Share -> Add to Home Screen first.'
    )
  }

  const permission = await Notification.requestPermission()
  if (permission !== 'granted') {
    throw new Error('Notification permission was denied by the browser.')
  }

  const keyRes = await apiClient.get('/push/vapid-public-key/')
  if (!keyRes.data?.configured || !keyRes.data?.public_key) {
    throw new Error(
      'Push keys are not set on the server yet. Add VAPID_PUBLIC_KEY & VAPID_PRIVATE_KEY in backend/.env.'
    )
  }

  const reg = await registerPushServiceWorker()
  let sub = await reg.pushManager.getSubscription()
  if (!sub) {
    sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(keyRes.data.public_key),
    })
  }

  const jsonSub = sub.toJSON()
  const label =
    deviceLabel.trim() ||
    (/iPhone|iPad|Android/i.test(navigator.userAgent) ? 'Mobile Phone' : 'Desktop / Laptop')

  const saved = await apiClient.post('/push/subscriptions/', {
    endpoint: jsonSub.endpoint,
    p256dh: jsonSub.keys?.p256dh || '',
    auth: jsonSub.keys?.auth || '',
    device_label: label,
    notification_mode: notificationMode,
    branch_scope: branchScope,
  })
  return saved.data
}

export async function disablePhoneAlerts(subId = null) {
  try {
    const sub = await getBrowserPushSubscription()
    if (sub) {
      await sub.unsubscribe()
    }
  } catch {
    // Ignore browser unsubscribe errors
  }
  if (subId) {
    await apiClient.delete(`/push/subscriptions/${subId}/`)
  }
}
