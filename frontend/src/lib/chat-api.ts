import type {
  ApiErrorPayload,
  ChatMessageRequest,
  ChatSessionRequest,
  ChatSessionResponse,
  SendMessageResponse,
} from "@/lib/chat-types";

export class ApiError extends Error {
  detail: string;
  status: number;

  constructor(message: string, detail: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.detail = detail;
    this.status = status;
  }
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!response.ok) {
    let detail = "unexpected_error";

    try {
      const errorPayload = (await response.json()) as ApiErrorPayload;
      detail = errorPayload.detail ?? detail;
    } catch {
      detail = response.statusText || detail;
    }

    throw new ApiError(`API request failed with status ${response.status}`, detail, response.status);
  }

  return (await response.json()) as T;
}

export function createOrResumeSession(payload: ChatSessionRequest): Promise<ChatSessionResponse> {
  return requestJson<ChatSessionResponse>("/api/v1/chat/session", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function sendMessage(payload: ChatMessageRequest): Promise<SendMessageResponse> {
  return requestJson<SendMessageResponse>("/api/v1/chat/messages", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
