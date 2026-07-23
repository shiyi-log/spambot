<script setup lang="ts">
import { computed, ref } from 'vue'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { ElMessage } from 'element-plus'
import { api, type ContentResponse } from '../api/client'
import { useSessionStore } from '../stores/session'

const queryClient = useQueryClient()
const session = useSessionStore()
const q = ref('')
const kind = ref('')
const editing = ref<any>(null)
const dialog = ref(false)
const creating = ref(false)
const canEdit = computed(() => session.user?.role === 'operator' || session.user?.role === 'admin')
const { data } = useQuery({
  queryKey: ['users', q, kind],
  queryFn: async () => (await api.get('/telegram-users', { params: { q: q.value || undefined, kind: kind.value || undefined } })).data,
})
const { data: content } = useQuery<ContentResponse>({
  queryKey: ['content'],
  queryFn: async () => (await api.get<ContentResponse>('/content')).data,
})

const previewText = computed(() => {
  if (!editing.value || !content.value) return ''
  const key = editing.value.kind === 'unrestricted' ? 'message.unrestricted' : editing.value.kind === 'limited_until' ? 'message.limited' : 'message.status_unavailable'
  const template = content.value.items.find((item) => item.key === key)?.text ?? ''
  return template
    .replaceAll('{display_name}', editing.value.display_name || 'User')
    .replaceAll('{limited_until_utc}', editing.value.limited_until || 'UTC deadline')
})
const previewKeyboard = computed(() => {
  if (!editing.value || !content.value) return []
  const key = editing.value.kind === 'unrestricted' ? 'keyboard.unrestricted' : editing.value.kind === 'limited_until' ? 'keyboard.limited' : ''
  return key ? (content.value.keyboards[key] ?? []) : []
})

function edit(row: any) {
  creating.value = false
  editing.value = {
    ...row,
    limited_until: row.limitedUntil,
    display_name: row.displayName,
    internal_reason: row.internalReason,
  }
  dialog.value = true
}

function createUser() {
  creating.value = true
  editing.value = {
    telegramUserId: '',
    kind: 'unknown',
    limited_until: null,
    display_name: '',
    internal_reason: '',
    version: null,
  }
  dialog.value = true
}

async function save() {
  if (!Number.isSafeInteger(Number(editing.value.telegramUserId)) || Number(editing.value.telegramUserId) <= 0) {
    ElMessage.error('请输入有效的 Telegram User ID')
    return
  }
  try {
    await api.put(`/telegram-users/${editing.value.telegramUserId}/restriction`, {
      kind: editing.value.kind,
      limited_until: editing.value.kind === 'limited_until' ? editing.value.limited_until : null,
      display_name: editing.value.display_name,
      internal_reason: editing.value.internal_reason,
      version: editing.value.version,
    })
    dialog.value = false
    await queryClient.invalidateQueries({ queryKey: ['users'] })
    ElMessage.success('状态已更新')
  } catch (error: any) {
    if (error.response?.status === 409) {
      ElMessage.error('状态已被其他管理员修改，请刷新后重试')
      return
    }
    ElMessage.error(error.response?.data?.detail ?? '状态更新失败')
  }
}
</script>

<template>
  <div>
    <h1>Telegram 用户</h1>
    <div class="toolbar">
      <div class="filters">
        <el-input v-model="q" clearable placeholder="User ID 或显示名" />
        <el-select v-model="kind" clearable placeholder="全部状态">
        <el-option label="无限制" value="unrestricted" />
        <el-option label="限制至" value="limited_until" />
        <el-option label="未知" value="unknown" />
        </el-select>
      </div>
      <el-button v-if="canEdit" type="primary" @click="createUser">新增用户</el-button>
    </div>
    <el-table :data="data?.items ?? []">
      <el-table-column prop="telegramUserId" label="User ID" />
      <el-table-column prop="displayName" label="显示名" />
      <el-table-column prop="kind" label="状态" />
      <el-table-column prop="limitedUntil" label="截止时间" />
      <el-table-column v-if="canEdit" label="操作" width="90">
        <template #default="scope"><el-button link type="primary" @click="edit(scope.row)">编辑</el-button></template>
      </el-table-column>
    </el-table>
    <el-dialog v-model="dialog" :title="creating ? '新增 Telegram 用户' : '编辑限制状态'" width="min(760px, 92vw)">
      <div class="status-editor">
        <el-form v-if="editing" label-position="top">
          <el-form-item v-if="creating" label="Telegram User ID">
            <el-input v-model="editing.telegramUserId" inputmode="numeric" placeholder="例如 10001" />
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="editing.kind">
              <el-option label="无限制" value="unrestricted" />
              <el-option label="限制至" value="limited_until" />
              <el-option label="未知" value="unknown" />
            </el-select>
          </el-form-item>
          <el-form-item v-if="editing.kind === 'limited_until'" label="UTC 截止时间">
            <el-input v-model="editing.limited_until" placeholder="2026-08-01T12:00:00Z" />
          </el-form-item>
          <el-form-item label="显示名"><el-input v-model="editing.display_name" /></el-form-item>
          <el-form-item label="内部原因"><el-input v-model="editing.internal_reason" type="textarea" /></el-form-item>
        </el-form>
        <section class="message-preview">
          <h2>最终回复预览</h2><pre>{{ previewText }}</pre>
          <h3 v-if="previewKeyboard.length">Reply Keyboard</h3>
          <div v-for="(row, index) in previewKeyboard" :key="index" class="keyboard-row">
            <span v-for="button in row" :key="button">{{ button }}</span>
          </div>
        </section>
      </div>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="save">确认更新</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.toolbar { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 14px; }
.filters { display: flex; gap: 10px; max-width: 620px; flex: 1; }
.status-editor { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
.message-preview { border-left: 1px solid #dfe3e8; padding-left: 18px; min-width: 0; }
.message-preview pre { white-space: pre-wrap; overflow-wrap: anywhere; font: inherit; color: #475569; }
.message-preview h3 { font-size: 14px; margin: 18px 0 8px; }
.keyboard-row { display: flex; gap: 6px; margin-top: 6px; }
.keyboard-row span { flex: 1; min-width: 0; padding: 8px; border: 1px solid #cbd5e1; background: #f8fafc; text-align: center; overflow-wrap: anywhere; }
@media (max-width: 640px) {
  .toolbar, .filters, .status-editor { display: grid; grid-template-columns: 1fr; }
  .message-preview { border-left: 0; border-top: 1px solid #dfe3e8; padding: 14px 0 0; }
}
</style>
