<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { api } from '../api/client'

const { data, isLoading } = useQuery({ queryKey: ['overview'], queryFn: async () => (await api.get('/overview')).data })
</script>

<template>
  <div><h1>概览</h1><el-skeleton :loading="isLoading" animated><template #default>
    <div class="metrics">
      <div><span>用户</span><strong>{{ data?.users ?? 0 }}</strong></div>
      <div><span>当前受限</span><strong>{{ data?.limitedUsers ?? 0 }}</strong></div>
      <div><span>24 小时对话</span><strong>{{ data?.conversationEvents24h ?? 0 }}</strong></div>
      <div><span>24 小时错误</span><strong>{{ data?.errors24h ?? 0 }}</strong></div>
      <div><span>内容版本</span><strong>v{{ data?.contentVersion ?? 0 }}</strong></div>
      <div><span>Bot Token</span><strong>{{ data?.botConfigured ? '已配置' : '未配置' }}</strong></div>
    </div>
    <section class="recent"><h2>最近变更</h2><el-table :data="data?.recentChanges ?? []" empty-text="暂无变更"><el-table-column prop="createdAt" label="时间"/><el-table-column prop="action" label="动作"/><el-table-column prop="objectType" label="对象类型"/><el-table-column prop="objectId" label="对象"/></el-table></section>
  </template></el-skeleton></div>
</template>

<style scoped>
.metrics { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); border:1px solid #dfe3e8; }
.metrics div { padding:16px; border-right:1px solid #dfe3e8; border-bottom:1px solid #dfe3e8; }
.metrics span { display:block; color:#64748b; font-size:13px; }
.metrics strong { display:block; margin-top:6px; font-size:24px; }
.recent { margin-top:24px; }
.recent h2 { font-size:16px; }
@media (max-width:640px) { .metrics { grid-template-columns:repeat(2,minmax(0,1fr)); } }
</style>
