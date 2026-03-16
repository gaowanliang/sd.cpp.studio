export interface PluginConfigFieldSchema {
  name: string
  label: string
  type: 'boolean' | 'string' | 'password' | 'number'
  default: unknown
  description: string
}

export interface PluginActionSchema {
  id: string
  label: string
  icon: string
}

export interface PluginMetadata {
  name: string
  display_name: string
  description: string
  config_schema: PluginConfigFieldSchema[]
  actions: PluginActionSchema[]
  config: Record<string, unknown>
}
