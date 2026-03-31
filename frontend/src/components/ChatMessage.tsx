import { User } from "lucide-react";

export interface Message {
  id: string;
  content: string;
  sender: "agent" | "lead";
  timestamp: string;
}

interface ChatMessageProps {
  message: Message;
}

const ChatMessage = ({ message }: ChatMessageProps) => {
  const isAgent = message.sender === "agent";

  return (
    <div className={`flex gap-3 ${isAgent ? "justify-start" : "justify-end"}`}>
      {isAgent && (
        <div className="h-8 w-8 rounded-lg bg-primary/20 border border-primary/30 overflow-hidden flex-shrink-0 flex items-center justify-center mt-1">
          <img src="/favIcon.png" alt="Logo do AutoPré" className="h-6 w-6 object-contain" />
        </div>
      )}
      <div className={`max-w-[75%] space-y-1`}>
        <div
          className={`px-4 py-3 rounded-2xl text-sm leading-relaxed ${
            isAgent
              ? "bg-card border shadow-sm rounded-tl-md"
              : "bg-lead text-foreground rounded-tr-md"
          }`}
        >
          {message.content}
        </div>
        <p className={`text-[11px] text-muted-foreground px-1 ${isAgent ? "text-left" : "text-right"}`}>
          {message.timestamp}
        </p>
      </div>
      {!isAgent && (
        <div className="h-8 w-8 rounded-lg bg-secondary flex-shrink-0 flex items-center justify-center mt-1">
          <User className="h-4 w-4 text-muted-foreground" />
        </div>
      )}
    </div>
  );
};

export default ChatMessage;
