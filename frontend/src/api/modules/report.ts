import { blob } from '../client'
export async function download(path: string, filename: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(await blob(path))
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(link.href), 30000)
}
