<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useSessionStore } from '../stores/session'

const username = ref('admin'); const password = ref(''); const error = ref(''); const loading = ref(false)
const session = useSessionStore(); const router = useRouter()
async function submit() {
  loading.value = true; error.value = ''
  try { await session.login(username.value, password.value); await router.push('/workspace/overview') }
  catch { error.value = '账号或密码错误' } finally { loading.value = false }
}
</script>
<template>
  <main class="login-page"><form class="login-panel" @submit.prevent="submit">
    <p class="brand">Account Status Assistant</p><h1>管理端登录</h1>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-form label-position="top"><el-form-item label="账号"><el-input v-model="username" /></el-form-item>
    <el-form-item label="密码"><el-input v-model="password" type="password" show-password /></el-form-item></el-form>
    <el-button native-type="submit" type="primary" :loading="loading">登录</el-button>
  </form></main>
</template>
