import type { Message } from "@/components/ChatMessage";
import type { MessagePayload } from "@/lib/chat-types";

const timeFormatter = new Intl.DateTimeFormat("pt-BR", {
  hour: "2-digit",
  minute: "2-digit",
});

export function toUiMessage(message: MessagePayload): Message {
  return {
    id: message.id,
    content: message.content,
    sender: message.author === "CLIENT" ? "lead" : "agent",
    timestamp: timeFormatter.format(new Date(message.created_at)),
  };
}
