/**
 * TypeScript type definitions for Quill frontend.
 * Mirrors the Python backend data structures.
 */

export interface NoteMeta {
  file_path: string;
  title: string;
  platform: string;
  tags: string[];
  summary: string;
  source_url: string;
  author: string;
  captured_at: string;
  modified_time: number;
  snippet?: string;  // Only present in search results
}

export interface TagInfo {
  tag: string;
  count: number;
}

export interface HistoryItem {
  url: string;
  title: string;
  file_path: string;
  status: 'success' | 'failed';
  error: string;
  timestamp: string;
}

export interface ProviderInfo {
  id: string;
  name: string;
  remark: string;
  website: string;
  api_key: string;
  get_key_url: string;
  base_url: string;
  model: string;
  enabled: boolean;
  is_full_url: boolean;
}

export interface QuillConfig {
  notes_save_path: string;
  obsidian_subfolder: string | null;
  open_method: string;
  custom_open_path: string;
  providers: ProviderInfo[];
  active_provider_id: string;
  speech_provider: string;
  whisper_model: string;
  speech_max_duration: number;
  whisper_cache_dir: string;
  siliconflow_api_key: string;
  bilibili_sessdata: string;
  temp_dir: string;
  enable_todos: boolean;
  include_raw_transcript: boolean;
  max_key_points: number;
  max_quotes: number;
  max_tags: number;
  recent_notes_count: number;
  custom_player_path: string;
  save_history: boolean;
  history_file: string;
  // Legacy fields (kept for compatibility)
  llm_provider?: string;
  deepseek_api_key?: string;
  deepseek_base_url?: string;
  deepseek_model?: string;
}

export interface Stats {
  total_notes: number;
  this_month: number;
  total_tags: number;
  platform_distribution: Record<string, number>;
  most_used_tags: TagInfo[];
}

export interface GraphNode {
  id: string;
  title: string;
  tags: string[];
  platform: string;
  modified_time: number;
}

export interface GraphEdge {
  source: string;
  target: string;
  type: 'tag' | 'semantic';
  weight: number;
  shared_tags?: string[];
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface ExtractionResult {
  file_path: string;
  title: string;
  warning?: string;
}

export interface BatchSummary {
  total: number;
  success: number;
  failed: number;
  elapsed_seconds: number;
  results: Array<{
    url: string;
    success: boolean;
    file_path: string;
    title: string;
    error: string;
  }>;
}

export interface UpdateInfo {
  latest_version: string;
  download_url: string;
}

export interface UrlPreview {
  url: string;
  platform: string;
  title: string;
  author: string;
  error?: string;
}

export interface DuplicateCheck {
  duplicate: boolean;
  note?: NoteMeta;
  reason?: string;
}

export interface Backlink {
  file_path: string;
  title: string;
  snippet: string;
}

export interface NoteGroup {
  key: string;
  notes: NoteMeta[];
}

export interface TrashItem extends NoteMeta {
  trash_path: string;
  original_path: string;
  deleted_at: number;
}

export interface DiffResult {
  success: boolean;
  diff_html?: string;
  added_lines?: number;
  removed_lines?: number;
  error?: string;
}
