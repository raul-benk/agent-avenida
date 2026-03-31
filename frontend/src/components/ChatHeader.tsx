import { RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";

interface ChatHeaderProps {
  conversationState?: "ATENDIMENTO" | "AGENDAMENTO" | "ENCERRADA";
  isBusy?: boolean;
  onReset?: () => void;
}

const ChatHeader = ({ conversationState = "ATENDIMENTO", isBusy = false, onReset }: ChatHeaderProps) => {
  const statusLabel = isBusy ? "Processando" : conversationState === "ENCERRADA" ? "Encerrada" : "Online";
  const statusClassName = isBusy
    ? "text-amber-800 bg-amber-100"
    : conversationState === "ENCERRADA"
      ? "text-muted-foreground bg-secondary"
      : "text-success-foreground bg-primary/20";

  return (
    <header className="h-16 border-b bg-card flex items-center justify-between px-6">
      <div className="flex items-center gap-3">
        <div className="h-9 w-9 rounded-xl bg-primary/20 border border-primary/30 overflow-hidden flex items-center justify-center">
          <img src="/favIcon.png" alt="Logo do AutoPré" className="h-7 w-7 object-contain" />
        </div>
        <div>
          <h1 className="text-sm font-semibold text-foreground leading-tight">AutoPré</h1>
          <p className="text-xs text-muted-foreground">Assistente de pré-atendimento</p>
        </div>
      </div>
      <div className="flex items-center gap-2">
        <span className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full ${statusClassName}`}>
          <span className={`h-1.5 w-1.5 rounded-full ${isBusy ? "bg-amber-600 animate-pulse" : "bg-success-foreground"}`} />
          {statusLabel}
        </span>
        <Button type="button" variant="outline" size="sm" onClick={onReset} disabled={isBusy}>
          <RotateCcw className="h-4 w-4" />
          Novo teste
        </Button>
      </div>
    </header>
  );
};

export default ChatHeader;
