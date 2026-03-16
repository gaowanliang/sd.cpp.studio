const BASE = '/api'

import type { PluginMetadata } from '@/types/plugin'

export async function fetchHealth(): Promise<{ status: string; model_loaded: boolean; current_config?: Record<string, string> }> {
  const res = await fetch(`${BASE}/health`)
  return res.json()
}

export async function submitLoadModel(params: Record<string, string>): Promise<{ status: string; current_config: Record<string, string> }> {
  const formData = new FormData()
  for (const [key, val] of Object.entries(params)) {
    formData.append(key, val)
  }
  const res = await fetch(`${BASE}/load`, {
    method: 'POST',
    body: formData,
  })
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to load model')
  }
  return res.json()
}

export async function fetchConfig(): Promise<{ config: Record<string, unknown> }> {
  const res = await fetch(`${BASE}/config`)
  return res.json()
}

export async function fetchModels(): Promise<{
  items: string[]
  models: { name: string; path: string; size_mb: number }[]
  unets: { name: string; path: string; size_mb: number }[]
  text_encoders: { name: string; path: string; size_mb: number }[]
  vaes: { name: string; path: string; size_mb: number }[]
  loras: { name: string; path: string; size_mb: number }[]
}> {
  const res = await fetch(`${BASE}/models`)
  return res.json()
}

export async function fetchDownloadSources(): Promise<{
  sources: { id: string; label: string; repo: string; target_dir: string; recommended: string[] }[]
}> {
  const res = await fetch(`${BASE}/downloads`)
  return res.json()
}

export async function fetchDownloadFiles(sourceId: string): Promise<{
  files: { name: string; display_name?: string; recommended: boolean }[]
}> {
  const res = await fetch(`${BASE}/downloads/${sourceId}/files`)
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to fetch files')
  }
  return res.json()
}

export async function startDownload(
  sourceId: string,
  filename: string,
  options?: { token?: string; method?: string },
): Promise<{ task_id: string }> {
  const res = await fetch(`${BASE}/downloads`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      source_id: sourceId,
      filename,
      token: options?.token,
      method: options?.method,
    }),
  })
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to start download')
  }
  return res.json()
}

export async function fetchDownloadStatus(taskId: string): Promise<{
  status: 'queued' | 'downloading' | 'completed' | 'error'
  downloaded: number
  total: number
  path: string
  error?: string
}> {
  const res = await fetch(`${BASE}/downloads/status/${taskId}`)
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to fetch download status')
  }
  return res.json()
}

export async function fetchDownloadTargets(): Promise<{
  targets: { id: string; label: string; path: string }[]
  default_id?: string
}> {
  const res = await fetch(`${BASE}/downloads/targets`)
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to fetch download targets')
  }
  return res.json()
}

export async function startUrlDownload(params: {
  url: string
  target_dir?: string
  filename?: string
  headers?: Record<string, string>
  civitai_token?: string
  method?: string
}): Promise<{ task_id: string }> {
  const res = await fetch(`${BASE}/downloads/url`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(params),
  })
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to start download')
  }
  return res.json()
}

export async function fetchDownloadTasks(params?: {
  include_finished?: boolean
  limit?: number
}): Promise<{ tasks: any[] }> {
  const query = new URLSearchParams()
  if (params?.include_finished === false) query.set('include_finished', 'false')
  if (params?.limit) query.set('limit', String(params.limit))
  const suffix = query.toString() ? `?${query.toString()}` : ''
  const res = await fetch(`${BASE}/downloads/tasks${suffix}`)
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to fetch download tasks')
  }
  return res.json()
}

export async function pauseDownloadTask(taskId: string): Promise<{ task: any }> {
  const res = await fetch(`${BASE}/downloads/task/pause`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ task_id: taskId }),
  })
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to pause download')
  }
  return res.json()
}

export async function resumeDownloadTask(taskId: string): Promise<{ task: any }> {
  const res = await fetch(`${BASE}/downloads/task/resume`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ task_id: taskId }),
  })
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to resume download')
  }
  return res.json()
}

export async function cancelDownloadTask(taskId: string, deleteTemp = true): Promise<{ task: any }> {
  const res = await fetch(`${BASE}/downloads/task/cancel`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ task_id: taskId, delete_temp: deleteTemp }),
  })
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to cancel download')
  }
  return res.json()
}

export async function fetchLocalDownloadFiles(targetId: string): Promise<{ target_id: string; items: any[] }> {
  const res = await fetch(`${BASE}/downloads/files?target_id=${encodeURIComponent(targetId)}`)
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to fetch downloaded files')
  }
  return res.json()
}

export async function deleteLocalDownloadFile(targetId: string, relativePath: string): Promise<{ removed: any }> {
  const res = await fetch(`${BASE}/downloads/file/delete`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ target_id: targetId, relative_path: relativePath }),
  })
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to delete file')
  }
  return res.json()
}

export async function fetchDownloadSettings(): Promise<{
  civitai_token: string
  has_civitai_token: boolean
  hf_token: string
  has_hf_token: boolean
  aria2_url: string
  aria2_secret: string
  has_aria2: boolean
}> {
  const res = await fetch(`${BASE}/downloads/settings`)
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to fetch download settings')
  }
  return res.json()
}

export async function saveDownloadSettings(payload: {
  civitai_token?: string
  hf_token?: string
  clear?: boolean
  aria2_url?: string
  aria2_secret?: string
}): Promise<{
  civitai_token: string
  has_civitai_token: boolean
  hf_token: string
  has_hf_token: boolean
  aria2_url: string
  aria2_secret: string
  has_aria2: boolean
}> {
  const res = await fetch(`${BASE}/downloads/settings`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to save download settings')
  }
  return res.json()
}

export async function testAria2Connection(payload: {
  aria2_url?: string
  aria2_secret?: string
}): Promise<{ ok: boolean; version?: { version?: string; enabledFeatures?: string[] } }> {
  const res = await fetch(`${BASE}/downloads/aria2/test`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || 'Failed to connect to aria2')
  }
  return res.json()
}

// ---------------------------------------------------------------------------
// Plugins
// ---------------------------------------------------------------------------
export async function fetchPlugins(): Promise<{ plugins: PluginMetadata[] }> {
  const res = await fetch(`${BASE}/plugins`)
  return res.json()
}

export async function updatePluginConfig(
  name: string,
  config: Record<string, unknown>,
): Promise<{ config: Record<string, unknown> }> {
  const res = await fetch(`${BASE}/plugins/${name}/config`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ config }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || 'Failed to update plugin config')
  }
  return res.json()
}

export async function invokePluginAction(
  pluginName: string,
  actionId: string,
  payload: Record<string, unknown>,
): Promise<Record<string, unknown>> {
  const res = await fetch(`${BASE}/plugins/${pluginName}/action`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action_id: actionId, payload }),
  })
  return res.json()
}
