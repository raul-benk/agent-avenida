import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import ChatHeader from "@/components/ChatHeader";
import ChatMessage, { type Message } from "@/components/ChatMessage";
import ChatInput from "@/components/ChatInput";
import ConversationSidebar from "@/components/ConversationSidebar";
import VehicleShowcase from "@/components/VehicleShowcase";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/sonner";
import { ApiError, createOrResumeSession, sendMessage } from "@/lib/chat-api";
import { toUiMessage } from "@/lib/chat-mappers";
import type { ChatSessionResponse } from "@/lib/chat-types";

const CHAT_SESSION_QUERY_KEY = ["chat-session"];
const CHAT_STORAGE_KEY = "agent-zoi:conversation-id";

async function bootstrapSession(initialVehicleInterest?: string): Promise<ChatSessionResponse> {
  const storedConversationId = window.localStorage.getItem(CHAT_STORAGE_KEY) ?? undefined;

  try {
    const session = await createOrResumeSession({
      conversation_id: storedConversationId,
      contact: {},
      channel: "webchat",
      initial_vehicle_interest: initialVehicleInterest,
    });

    window.localStorage.setItem(CHAT_STORAGE_KEY, session.conversation.id);
    return session;
  } catch (error) {
    if (error instanceof ApiError && error.detail === "conversation_not_found" && storedConversationId) {
      window.localStorage.removeItem(CHAT_STORAGE_KEY);
      const session = await createOrResumeSession({
        contact: {},
        channel: "webchat",
        initial_vehicle_interest: initialVehicleInterest,
      });
      window.localStorage.setItem(CHAT_STORAGE_KEY, session.conversation.id);
      return session;
    }

    throw error;
  }
}

const Index = () => {
  const bottomRef = useRef<HTMLDivElement>(null);
  const queryClient = useQueryClient();
  const [adVehicleInterest, setAdVehicleInterest] = useState("");

  const sessionQuery = useQuery({
    queryKey: CHAT_SESSION_QUERY_KEY,
    queryFn: () => bootstrapSession(),
    staleTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  });

  const sendMessageMutation = useMutation({
    mutationFn: async (content: string) => {
      const conversationId = sessionQuery.data?.conversation.id;

      if (!conversationId) {
        throw new Error("conversation_not_ready");
      }

      return sendMessage({
        conversation_id: conversationId,
        message: {
          author: "CLIENT",
          content,
          content_type: "text",
        },
      });
    },
    onMutate: async (content: string) => {
      const optimisticMessage = {
        id: `optimistic-${Date.now()}`,
        author: "CLIENT" as const,
        content,
        created_at: new Date().toISOString(),
      };

      await queryClient.cancelQueries({ queryKey: CHAT_SESSION_QUERY_KEY });
      const previousSession = queryClient.getQueryData<ChatSessionResponse | undefined>(CHAT_SESSION_QUERY_KEY);

      queryClient.setQueryData<ChatSessionResponse | undefined>(CHAT_SESSION_QUERY_KEY, (current) => {
        if (!current) {
          return current;
        }

        return {
          ...current,
          messages: [...current.messages, optimisticMessage],
        };
      });

      return { optimisticMessageId: optimisticMessage.id, previousSession };
    },
    onSuccess: (response) => {
      queryClient.setQueryData<ChatSessionResponse | undefined>(CHAT_SESSION_QUERY_KEY, (current) => {
        if (!current) {
          return undefined;
        }

        const stableMessages = current.messages.filter((message) => !message.id.startsWith("optimistic-"));
        return {
          ...current,
          conversation: response.conversation,
          messages: [...stableMessages, ...response.appended_messages],
          sidebar: response.sidebar,
          showcase: response.showcase,
          maestro: response.maestro,
          processing: response.processing,
          scheduling: response.scheduling,
          diagnostics: response.diagnostics,
        };
      });
    },
    onError: (error, _content, context) => {
      if (context?.previousSession) {
        queryClient.setQueryData(CHAT_SESSION_QUERY_KEY, context.previousSession);
      }

      const message =
        error instanceof ApiError
          ? `Falha ao enviar mensagem: ${error.detail}`
          : "Falha ao enviar mensagem para o backend.";

      toast.error(message);
      void queryClient.refetchQueries({ queryKey: CHAT_SESSION_QUERY_KEY, type: "active" });
    },
  });

  const session = sessionQuery.data;
  const messages: Message[] = session?.messages.map(toUiMessage) ?? [];
  const isTyping = sendMessageMutation.isPending;
  const isConversationClosed = session?.conversation.state === "ENCERRADA";

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isTyping]);

  const handleSend = (content: string) => {
    sendMessageMutation.mutate(content);
  };

  const handleResetConversation = async () => {
    if (isTyping) {
      return;
    }

    window.localStorage.removeItem(CHAT_STORAGE_KEY);
    const freshSession = await bootstrapSession();
    queryClient.setQueryData(CHAT_SESSION_QUERY_KEY, freshSession);
    toast.success("Novo teste iniciado.");
  };

  const handleStartWithAdContext = async () => {
    const trimmedInterest = adVehicleInterest.trim();
    if (!trimmedInterest || isTyping) {
      return;
    }

    window.localStorage.removeItem(CHAT_STORAGE_KEY);
    const seededSession = await bootstrapSession(trimmedInterest);
    queryClient.setQueryData(CHAT_SESSION_QUERY_KEY, seededSession);
    setAdVehicleInterest("");
    toast.success("Teste iniciado com contexto de anúncio.");
  };

  if (sessionQuery.isLoading) {
    return (
      <div className="h-screen flex items-center justify-center bg-background px-6">
        <div className="w-full max-w-md rounded-3xl border bg-card p-8 shadow-sm">
          <p className="text-sm font-semibold text-foreground">Conectando ao motor de conversa</p>
          <p className="mt-2 text-sm text-muted-foreground">
            Criando ou retomando a sessão atual do atendimento.
          </p>
        </div>
      </div>
    );
  }

  if (sessionQuery.isError || !session) {
    return (
      <div className="h-screen flex items-center justify-center bg-background px-6">
        <div className="w-full max-w-md rounded-3xl border bg-card p-8 shadow-sm space-y-4">
          <div>
            <p className="text-sm font-semibold text-foreground">Não foi possível conectar ao backend</p>
            <p className="mt-2 text-sm text-muted-foreground">
              Verifique se a API está ativa e se o frontend consegue acessar `/api/v1/chat/session`.
            </p>
          </div>
          <Button onClick={() => sessionQuery.refetch()}>Tentar novamente</Button>
        </div>
      </div>
    );
  }

  return (
    <div className="h-screen flex flex-col bg-background">
      <ChatHeader
        conversationState={session.conversation.state}
        isBusy={isTyping}
        onReset={() => void handleResetConversation()}
      />
      <div className="flex-1 flex min-h-0">
        {/* Chat area */}
        <div className="flex-1 flex flex-col min-w-0">
          <div className="flex-1 overflow-y-auto scrollbar-thin p-6">
            <div className="max-w-3xl mx-auto space-y-5">
              {messages.length === 0 && (
                <div className="rounded-3xl border bg-card px-5 py-4 shadow-sm space-y-4">
                  <div>
                    <p className="text-sm font-semibold text-foreground">Sessão iniciada</p>
                    <p className="mt-1 text-sm text-muted-foreground">
                      Envie a primeira mensagem para começar o pré-atendimento.
                    </p>
                  </div>
                  <div className="rounded-2xl border bg-background p-4 space-y-3">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        Contexto do anúncio
                      </p>
                      <p className="mt-1 text-sm text-muted-foreground">
                        Use este campo para iniciar um teste já com veículo de interesse definido, simulando um lead que veio de anúncio específico.
                      </p>
                    </div>
                    <div className="flex flex-col gap-3 sm:flex-row">
                      <input
                        type="text"
                        value={adVehicleInterest}
                        onChange={(event) => setAdVehicleInterest(event.target.value)}
                        placeholder="Ex.: Honda CR-V LX"
                        className="flex-1 h-11 px-4 rounded-xl border bg-card text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring/40 transition-shadow"
                      />
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => void handleStartWithAdContext()}
                        disabled={isTyping || !adVehicleInterest.trim()}
                      >
                        Iniciar com veículo
                      </Button>
                    </div>
                  </div>
                </div>
              )}
              {messages.map((msg) => (
                <ChatMessage key={msg.id} message={msg} />
              ))}
              {session.showcase && session.showcase.items.length > 0 && (
                <VehicleShowcase showcase={session.showcase} />
              )}
              {isTyping && (
                <div className="flex gap-3 justify-start">
                  <div className="h-8 w-8 rounded-lg bg-primary/20 border border-primary/30 overflow-hidden flex-shrink-0 flex items-center justify-center mt-1">
                    <img src="/favIcon.png" alt="Logo do AutoPré" className="h-6 w-6 object-contain" />
                  </div>
                  <div className="px-4 py-3 rounded-2xl rounded-tl-md bg-card border shadow-sm">
                    <div className="flex gap-1.5 items-center h-5">
                      <span className="h-2 w-2 rounded-full bg-muted-foreground/40 animate-bounce [animation-delay:0ms]" />
                      <span className="h-2 w-2 rounded-full bg-muted-foreground/40 animate-bounce [animation-delay:150ms]" />
                      <span className="h-2 w-2 rounded-full bg-muted-foreground/40 animate-bounce [animation-delay:300ms]" />
                    </div>
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          </div>
          <ChatInput
            onSend={handleSend}
            disabled={isTyping || isConversationClosed}
            placeholder={
              isConversationClosed
                ? "Conversa encerrada"
                : "Digite sua mensagem..."
            }
          />
        </div>

        {/* Sidebar */}
        <ConversationSidebar
          sidebar={session.sidebar}
          maestro={session.maestro}
          processing={session.processing}
          scheduling={session.scheduling}
          diagnostics={session.diagnostics}
        />
      </div>
    </div>
  );
};

export default Index;
