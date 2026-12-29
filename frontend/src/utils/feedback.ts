import { ElMessage, ElMessageBox } from 'element-plus'
export const success = (msg: string) => {
  ElMessage.success(msg)
}
export const fail = (e: unknown) => ElMessage.error((e as Error).message || '操作失败')
export const confirmAction = (text: string) =>
  ElMessageBox.confirm(text, '确认操作', { confirmButtonText: '确认', cancelButtonText: '取消' }).then(
    () => true,
    () => false,
  )
