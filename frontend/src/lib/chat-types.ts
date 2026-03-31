export interface ContactInput {
  name?: string | null;
  phone?: string | null;
  email?: string | null;
}

export interface ConversationPayload {
  id: string;
  state: "ATENDIMENTO" | "AGENDAMENTO" | "ENCERRADA";
  ai_active: boolean;
  channel: string;
}

export interface SidebarLeadPayload {
  name?: string | null;
  phone?: string | null;
  email?: string | null;
  city?: string | null;
  state?: string | null;
}

export interface SidebarPhasePayload {
  label: string;
  done: boolean;
  active: boolean;
}

export interface SidebarStatsPayload {
  message_count: number;
  elapsed_label: string;
  channel_label: string;
}

export interface SidebarPayload {
  lead: SidebarLeadPayload;
  status: "em_andamento" | "pendente" | "encerrada";
  journey_stage: string;
  phases: SidebarPhasePayload[];
  interest_summary?: string | null;
  next_steps: string[];
  stats: SidebarStatsPayload;
}

export interface MessagePayload {
  id: string;
  author: "CLIENT" | "AI" | "SYSTEM";
  content: string;
  created_at: string;
}

export interface MaestroPayload {
  command: string;
  reason: string;
  next_state: string;
  missing_fields: string[];
  response_brief?: string | null;
  confidence: number;
}

export interface ProcessingPayload {
  id: string;
  status: string;
  score_updated: boolean;
  list_info_updated: boolean;
  maestro_ran: boolean;
  created_at: string;
  finished_at?: string | null;
}

export interface SchedulingPayload {
  status: string;
  preferred_store?: string | null;
  preferred_slot?: string | null;
}

export interface VehicleShowcaseItemPayload {
  id: string;
  title: string;
  version?: string | null;
  year?: string | null;
  km?: number | null;
  price_brl?: number | null;
  color?: string | null;
  category?: string | null;
  match_reason?: string | null;
}

export interface VehicleShowcasePayload {
  headline: string;
  follow_up_question?: string | null;
  items: VehicleShowcaseItemPayload[];
}

export interface AgentCostPayload {
  agent_name: string;
  model?: string | null;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
}

export interface AgentLogPayload {
  id: string;
  agent_name: string;
  status: string;
  prompt_version?: string | null;
  latency_ms?: number | null;
  created_at: string;
  model?: string | null;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  summary?: string | null;
  error?: string | null;
}

export interface DiagnosticsPayload {
  total_input_tokens: number;
  total_output_tokens: number;
  total_cost_usd: number;
  costs_by_agent: AgentCostPayload[];
  logs: AgentLogPayload[];
}

export interface ChatSessionRequest {
  conversation_id?: string;
  contact: ContactInput;
  channel: string;
  initial_vehicle_interest?: string | null;
}

export interface ChatSessionResponse {
  conversation: ConversationPayload;
  messages: MessagePayload[];
  sidebar: SidebarPayload;
  showcase?: VehicleShowcasePayload | null;
  maestro?: MaestroPayload | null;
  processing?: ProcessingPayload | null;
  scheduling?: SchedulingPayload | null;
  diagnostics?: DiagnosticsPayload | null;
}

export interface ChatMessageRequest {
  conversation_id: string;
  message: {
    author: "CLIENT";
    content: string;
    content_type: "text";
  };
}

export interface SendMessageResponse {
  conversation: ConversationPayload;
  appended_messages: MessagePayload[];
  sidebar: SidebarPayload;
  showcase?: VehicleShowcasePayload | null;
  maestro?: MaestroPayload | null;
  processing?: ProcessingPayload | null;
  scheduling?: SchedulingPayload | null;
  diagnostics?: DiagnosticsPayload | null;
}

export interface ApiErrorPayload {
  detail: string;
}
