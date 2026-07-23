<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { ElMessage } from 'element-plus'
import { api } from '../api/client'

const client = useQueryClient()
const dialog = ref(false)
const form = reactive({ username: '', password: '', role: 'viewer' })
const { data } = useQuery({ queryKey: ['admins'], queryFn: async () => (await api.get('/admins')).data })

async function createAdmin() {
  try {
    await api.post('/admins', form)
    Object.assign(form, { username: '', password: '', role: 'viewer' })
    dialog.value = false
    await client.invalidateQueries({ queryKey: ['admins'] })
    ElMessage.success('管理员已创建')
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail ?? '创建失败')
  }
}

async function updateAdmin(row: any) {
  try {
    await api.put(`/admins/${row.id}`, { role: row.role, is_active: row.isActive })
    await client.invalidateQueries({ queryKey: ['admins'] })
    ElMessage.success('管理员已更新')
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail ?? '更新失败')
    await client.invalidateQueries({ queryKey: ['admins'] })
  }
}
</script>

<template>
  <div>
    <div class="page-head"><h1>管理员</h1><el-button type="primary" @click="dialog = true">新增管理员</el-button></div>
    <el-table :data="data?.items ?? []">
      <el-table-column prop="username" label="账号" />
      <el-table-column label="角色" width="150"><template #default="scope"><el-select v-model="scope.row.role" @change="updateAdmin(scope.row)"><el-option label="只读" value="viewer"/><el-option label="运营" value="operator"/><el-option label="管理员" value="admin"/></el-select></template></el-table-column>
      <el-table-column label="启用" width="90"><template #default="scope"><el-switch v-model="scope.row.isActive" @change="updateAdmin(scope.row)"/></template></el-table-column>
      <el-table-column prop="lastLoginAt" label="最近登录" />
    </el-table>
    <el-dialog v-model="dialog" title="新增管理员" width="min(480px, 92vw)">
      <el-form label-position="top"><el-form-item label="账号"><el-input v-model="form.username"/></el-form-item><el-form-item label="初始密码"><el-input v-model="form.password" type="password" show-password/></el-form-item><el-form-item label="角色"><el-select v-model="form.role"><el-option label="只读" value="viewer"/><el-option label="运营" value="operator"/><el-option label="管理员" value="admin"/></el-select></el-form-item></el-form>
      <template #footer><el-button @click="dialog=false">取消</el-button><el-button type="primary" @click="createAdmin">创建</el-button></template>
    </el-dialog>
  </div>
</template>

<style scoped>.page-head { display:flex; align-items:center; justify-content:space-between; gap:12px; margin-bottom:14px; }</style>
