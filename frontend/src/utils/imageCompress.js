// Fast client-side image compression before uploading vehicle photos
export async function compressImageFile(file, { maxDim = 1400, quality = 0.82 } = {}) {
  if (!file || !file.type?.startsWith('image/')) return file
  // Skip tiny images already under 180 KB
  if (file.size <= 180 * 1024) return file

  try {
    const bitmap =
      typeof createImageBitmap === 'function'
        ? await createImageBitmap(file)
        : await new Promise((resolve, reject) => {
            const img = new Image()
            const objUrl = URL.createObjectURL(file)
            img.onload = () => {
              URL.revokeObjectURL(objUrl)
              resolve(img)
            }
            img.onerror = (err) => {
              URL.revokeObjectURL(objUrl)
              reject(err)
            }
            img.src = objUrl
          })

    const srcW = bitmap.width
    const srcH = bitmap.height
    const scale = Math.min(1, maxDim / Math.max(srcW, srcH))
    const targetW = Math.max(1, Math.round(srcW * scale))
    const targetH = Math.max(1, Math.round(srcH * scale))

    const canvas = document.createElement('canvas')
    canvas.width = targetW
    canvas.height = targetH
    const ctx = canvas.getContext('2d')
    if (!ctx) return file
    ctx.drawImage(bitmap, 0, 0, targetW, targetH)
    if (typeof bitmap.close === 'function') bitmap.close()

    const blob = await new Promise((resolve) =>
      canvas.toBlob(resolve, 'image/jpeg', quality)
    )
    if (!blob || blob.size >= file.size) return file

    const safeName = (file.name || 'photo').replace(/\.[^.]+$/, '') + '.jpg'
    return new File([blob], safeName, { type: 'image/jpeg' })
  } catch {
    return file
  }
}
