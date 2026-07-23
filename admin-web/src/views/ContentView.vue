<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'; import { useQuery, useQueryClient } from '@tanstack/vue-query'; import { api, type ContentItem, type ContentResponse } from '../api/client'; import { ElMessage, ElMessageBox, ElNotification } from 'element-plus'; import { useSessionStore } from '../stores/session'
const client=useQueryClient(); const changes=reactive<Record<string,string>>({}); const attachmentPaths=reactive<Record<string,string>>({}); const preview=ref<any>(null); const versions=ref<any[]>([]); const historyOpen=ref(false); const savingKey=ref<string|null>(null)
const session=useSessionStore(); const canEdit=computed(()=>session.user?.role==='operator'||session.user?.role==='admin'); const canPublish=computed(()=>session.user?.role==='admin')
const contentNames: Record<string,string> = {
  'message.unrestricted':'账号当前无限制回复', 'message.thanks':'感谢结束回复',
  'message.recently_limited_question':'近期是否受限问题', 'message.recently_limited_yes':'近期受限选择“是”的回复',
  'message.recently_limited_no':'近期受限选择“否”的回复', 'message.limited':'账号受限通知',
  'message.why_reported':'被举报原因回复', 'message.tell_me_more':'更多说明回复',
  'message.generic_intro':'通用介绍回复', 'message.status_unavailable':'状态不可用回复',
  'button.unrestricted.thanks':'无限制状态：感谢按钮', 'button.unrestricted.non_contacts':'无限制状态：无法联系非联系人按钮',
  'button.recent.yes':'近期受限：是按钮', 'button.recent.no':'近期受限：否按钮',
  'button.limited.ok':'受限状态：好的按钮', 'button.limited.why':'受限状态：举报原因按钮',
  'button.limited.release':'受限状态：请求解除按钮', 'button.why.understand':'原因说明：已理解按钮',
  'button.why.more':'原因说明：了解更多按钮',
}
const kindNames: Record<string,string> = { message:'消息', button:'按钮' }
const keyboardNames: Record<string,string> = {
  'keyboard.unrestricted':'无限制状态键盘', 'keyboard.recent':'近期受限询问键盘',
  'keyboard.limited':'受限状态键盘', 'keyboard.why':'举报原因键盘',
}
const releaseStatusNames: Record<string,string> = { published:'已发布', archived:'已归档', draft:'草稿' }
const {data}=useQuery<ContentResponse>({queryKey:['content'],queryFn:async()=>(await api.get<ContentResponse>('/content')).data})
watch(data, value => value?.items.forEach((i:ContentItem)=>{ changes[i.key]=i.draftText; if(i.kind==='message') attachmentPaths[i.key]=i.draftAttachmentPath??'' }), {immediate:true})
const itemDirty=(item:ContentItem)=>changes[item.key]!==item.text || (item.kind==='message' && attachmentPaths[item.key]!== (item.attachmentPath??''))
const draftDirty=(item:ContentItem)=>changes[item.key]!==item.draftText || (item.kind==='message' && attachmentPaths[item.key]!== (item.draftAttachmentPath??''))
const dirty=computed(()=>data.value?.items.filter(itemDirty).length ?? 0)
async function showPreview(){ preview.value=(await api.post('/content/preview',{changes,attachment_paths:attachmentPaths})).data }
async function saveDraft(item:ContentItem){
  savingKey.value=item.key
  try {
    const response=await api.put(`/content/${item.key}/draft`,{text:changes[item.key],attachment_path:item.kind==='message'?(attachmentPaths[item.key]||null):null,base_version:data.value?.version,expected_revision:item.draftRevision})
    item.draftRevision=response.data.revision; item.draftText=response.data.draftText; item.draftAttachmentPath=response.data.draftAttachmentPath
    ElNotification({title:'草稿已保存',message:`“${contentNames[item.key]}”已保存为草稿，发布后才会对新会话生效。`,type:'success',duration:3500,position:'top-right'})
  } catch(error:any) {
    const conflict=error.response?.status===409
    ElNotification({title:conflict?'保存冲突':'保存失败',message:conflict?'该草稿已被其他管理员修改，请刷新页面后重新编辑。':(error.response?.data?.detail??'暂时无法保存草稿，请稍后重试。'),type:'error',duration:5000,position:'top-right'})
  } finally { savingKey.value=null }
}
async function publish(){ if (!data.value) return; await ElMessageBox.confirm(`即将发布 ${dirty.value} 项修改，发布后仅对新会话生效。`,'确认发布', { confirmButtonText:'确认发布', cancelButtonText:'取消', type:'warning', customClass:'admin-confirm-box' }); try { const response=await api.post('/content/publish',{expected_version:data.value.version,changes,attachment_paths:attachmentPaths}); await client.invalidateQueries({queryKey:['content']}); ElMessage.success(`已发布 v${response.data.version}，新会话立即生效`) } catch(error:any) { ElMessage.error(error.response?.status===409?'内容版本已更新，请刷新后重新发布':(error.response?.data?.detail??'发布失败')) } }
async function loadVersions(){ versions.value=(await api.get('/content/versions')).data.items; historyOpen.value=true }
async function rollback(v:number){ await ElMessageBox.confirm(`系统将基于版本 ${v} 创建一个新的发布版本，历史记录不会被删除。`,'确认回滚', { confirmButtonText:'确认回滚', cancelButtonText:'取消', type:'warning', customClass:'admin-confirm-box' }); await api.post(`/content/versions/${v}/rollback`); await client.invalidateQueries({queryKey:['content']}); ElMessage.success('已创建回滚版本') }
</script>
<template><div><div class="page-head"><div><h1>文案与按钮</h1><p>机器人保持英文输出，全部实际回复和按钮均可修改。</p></div><div><el-button aria-label="版本历史" @click="loadVersions">版本历史</el-button><el-button v-if="canEdit" aria-label="预览" @click="showPreview">预览</el-button><el-button v-if="canPublish" type="primary" :aria-label="`发布 (${dirty})`" :disabled="!dirty" @click="publish">发布 ({{ dirty }})</el-button></div></div>
<div class="content-grid"><section class="editor-list"><article v-for="item in data?.items" :key="item.key" class="content-row"><div class="meta"><strong>{{ contentNames[item.key] }}</strong><el-tag size="small" :type="item.kind==='button'?'warning':'info'">{{ kindNames[item.kind] }}</el-tag><el-tag v-if="item.draftRevision" size="small" type="success">草稿 r{{ item.draftRevision }}</el-tag></div><el-input v-model="changes[item.key]" :disabled="!canEdit || savingKey===item.key" :type="item.kind==='message'?'textarea':'text'" :autosize="item.kind==='message'?{minRows:2,maxRows:8}:undefined"/><div v-if="item.kind==='message'" class="attachment-field"><label :for="`attachment-${item.key}`">附件路径（可选）</label><el-input :id="`attachment-${item.key}`" v-model="attachmentPaths[item.key]" :disabled="!canEdit || savingKey===item.key" placeholder="例如：welcome.pdf（相对于 attachments 目录）" clearable/></div><div v-if="canEdit" class="row-actions"><el-button size="small" :loading="savingKey===item.key" :disabled="!draftDirty(item) || savingKey!==null" @click="saveDraft(item)">保存草稿</el-button></div></article></section>
<aside class="preview"><h2>键盘预览</h2><template v-for="(rows,key) in (preview?.keyboards ?? data?.keyboards)" :key="key"><strong>{{ keyboardNames[String(key)] }}</strong><div v-for="(row,index) in rows" :key="index" class="keyboard-row"><span v-for="button in row" :key="button">{{ button }}</span></div></template></aside></div>
<el-drawer v-model="historyOpen" title="版本历史"><div v-for="v in versions" :key="v.version" class="version-row"><span>版本 {{ v.version }} · {{ releaseStatusNames[v.status] ?? v.status }}</span><el-button v-if="canPublish" link @click="rollback(v.version)">回滚</el-button></div></el-drawer></div></template>

<style scoped>.attachment-field{margin-top:12px}.attachment-field label{display:block;margin-bottom:6px;color:#606873;font-size:13px}.row-actions{margin-top:10px}</style>
