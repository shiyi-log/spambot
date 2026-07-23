<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useSessionStore } from '../stores/session'
const session = useSessionStore(); const router = useRouter()
const nav = [['overview','概览'],['telegram-users','Telegram 用户'],['conversations','对话记录'],['content','文案与按钮'],['audit-logs','审计日志']]
async function logout(){ await session.logout(); await router.push('/login') }
</script>
<template><div class="shell"><aside><div class="logo">Status Admin <small>非官方</small></div>
  <nav><router-link v-for="item in nav" :key="item[0]" :to="`/workspace/${item[0]}`">{{ item[1] }}</router-link><router-link v-if="session.user?.role==='admin'" to="/workspace/admins">管理员</router-link><router-link v-if="session.user?.role==='admin'" to="/workspace/settings">系统设置</router-link></nav></aside>
  <section class="workspace"><header><span>{{ session.user?.username }} · {{ session.user?.role }}</span><el-button text @click="logout">退出</el-button></header><main><router-view /></main></section>
</div></template>
