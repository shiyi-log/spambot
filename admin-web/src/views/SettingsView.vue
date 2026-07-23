<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useQuery } from '@tanstack/vue-query'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api/client'

const form = reactive<any>({})
const botToken = ref('')
const runtimeLabels: Record<string, string> = {
  starting: '正在启动', running: '运行中', stopped: '已停止',
  error: '运行异常', not_configured: '未配置', unknown: '未知',
}
const runtimeLabel = computed(() => runtimeLabels[runtime.value?.bot] ?? '未知')
const tokenPlaceholder = computed(() => form.botTokenConfigured ? `${form.botTokenHint ?? 'Token'}（已保存）` : '请输入 Bot Token')
const { data: runtime, refetch: refetchRuntime } = useQuery({ queryKey: ['runtime'], queryFn: async () => (await api.get('/runtime/status')).data, refetchInterval: 3000 })
const { data } = useQuery({ queryKey: ['settings'], queryFn: async () => (await api.get('/settings')).data })
watch(data, (value) => Object.assign(form, value ?? {}))

async function save() {
  try {
    const response = await api.put('/settings', { bot_display_name: form.botDisplayName, default_locale: form.defaultLocale, conversation_ttl_seconds: form.conversationTtlSeconds, bot_token: botToken.value || null, clear_bot_token: false, expected_version: form.version })
    Object.assign(form, response.data)
    botToken.value = ''
    await refetchRuntime()
    ElMessage.success(response.data.botTokenConfigured ? 'Token 已安全保存，机器人正在连接 Telegram' : '设置已保存')
  } catch (error: any) {
    ElMessage.error(error.response?.status === 409 ? '设置已被其他管理员修改，请刷新后重试' : (error.response?.data?.detail ?? '保存失败'))
  }
}

async function reloadRuntime() {
  await ElMessageBox.confirm('重新加载后，机器人会使用当前已保存的 Token 和运行配置重新启动。', '确认重启机器人', { confirmButtonText: '确认重启', cancelButtonText: '取消', type: 'warning', customClass: 'admin-confirm-box' })
  await api.post('/runtime/reload')
  await refetchRuntime()
  ElMessage.success('运行配置已重新加载')
}

async function clearToken() {
  await ElMessageBox.confirm('清除后机器人将立即停止，重新配置有效 Token 后才能恢复运行。', '确认清除 Bot Token', { confirmButtonText: '确认清除', cancelButtonText: '取消', type: 'warning', customClass: 'admin-confirm-box' })
  const response = await api.put('/settings', { bot_display_name: form.botDisplayName, default_locale: form.defaultLocale, conversation_ttl_seconds: form.conversationTtlSeconds, bot_token: null, clear_bot_token: true, expected_version: form.version })
  Object.assign(form, response.data)
  botToken.value = ''
  await refetchRuntime()
  ElMessage.success('Bot Token 已清除，机器人已停止')
}
</script>

<template><div><h1>系统设置</h1><el-form class="settings-form" label-position="top"><el-form-item label="机器人显示名"><el-input v-model="form.botDisplayName"/></el-form-item><el-form-item label="会话有效期（秒）"><el-input-number v-model="form.conversationTtlSeconds" :min="60" :max="86400"/></el-form-item><el-form-item label="Bot Token"><el-input v-model="botToken" type="password" show-password autocomplete="new-password" :placeholder="tokenPlaceholder"/><div class="token-status"><el-tag :type="form.botTokenConfigured?'success':'info'">{{ form.botTokenConfigured?'已配置':'未配置' }}</el-tag><span v-if="form.botTokenConfigured" class="masked-token">{{ form.botTokenHint ?? '已安全保存' }}</span><span v-if="runtime?.botUsername">@{{ runtime.botUsername }}</span><span>运行状态：{{ runtimeLabel }}</span></div></el-form-item><div class="actions"><el-button type="primary" aria-label="保存并应用" @click="save">保存并应用</el-button><el-button aria-label="重启 Telegram 机器人" @click="reloadRuntime">重启 Telegram 机器人</el-button><el-button v-if="form.botTokenConfigured" type="danger" plain aria-label="清除 Token" @click="clearToken">清除 Token</el-button></div></el-form></div></template>

<style scoped>.settings-form { max-width:620px; }.actions,.token-status { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }.token-status { margin-top:8px; color:#64748b; font-size:13px; }.masked-token{font-family:monospace;letter-spacing:0;color:#475569}</style>
