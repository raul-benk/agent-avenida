import {
  AlertCircle,
  Car,
  CheckCircle2,
  ChevronRight,
  Clock,
  Mail,
  MapPin,
  Phone,
  User,
} from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type {
  DiagnosticsPayload,
  MaestroPayload,
  ProcessingPayload,
  SchedulingPayload,
  SidebarPayload,
} from "@/lib/chat-types";

interface ConversationSidebarProps {
  sidebar: SidebarPayload;
  maestro?: MaestroPayload | null;
  processing?: ProcessingPayload | null;
  scheduling?: SchedulingPayload | null;
  diagnostics?: DiagnosticsPayload | null;
}

const statusConfig = {
  em_andamento: { label: "Em andamento", icon: Clock, className: "text-success-foreground bg-primary/20" },
  pendente: { label: "Pendente", icon: AlertCircle, className: "text-amber-700 bg-amber-50" },
  encerrada: { label: "Encerrada", icon: CheckCircle2, className: "text-muted-foreground bg-secondary" },
};

const currencyFormatter = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 4,
  maximumFractionDigits: 6,
});

const dateTimeFormatter = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
});

const ConversationSidebar = ({ sidebar, maestro, processing, scheduling, diagnostics }: ConversationSidebarProps) => {
  const st = statusConfig[sidebar.status];
  const StatusIcon = st.icon;
  const leadName = sidebar.lead.name?.trim() || "Lead em identificação";
  const interestLabel = sidebar.interest_summary?.trim() || "Interesse ainda não identificado";
  const schedulingStatus = scheduling?.status ?? "NOT_STARTED";

  return (
    <aside className="w-80 border-l bg-card hidden lg:flex flex-col overflow-y-auto scrollbar-thin">
      {/* Lead card */}
      <div className="p-5 border-b">
        <h2 className="text-[11px] font-semibold uppercase tracking-widest text-muted-foreground mb-4">
          Lead
        </h2>
        <div className="flex items-center gap-3 mb-3">
          <div className="h-10 w-10 rounded-xl bg-secondary flex items-center justify-center">
            <User className="h-5 w-5 text-muted-foreground" />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-foreground truncate">{leadName}</p>
            <span className={`inline-flex items-center gap-1.5 text-[11px] font-medium px-2 py-0.5 rounded-full mt-0.5 ${st.className}`}>
              <StatusIcon className="h-3 w-3" />
              {st.label}
            </span>
          </div>
        </div>
        <div className="space-y-1.5 mt-3">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <Phone className="h-3.5 w-3.5" />
            <span>{sidebar.lead.phone || "Telefone não informado"}</span>
          </div>
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <Mail className="h-3.5 w-3.5" />
            <span>{sidebar.lead.email || "E-mail não informado"}</span>
          </div>
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <MapPin className="h-3.5 w-3.5" />
            <span>{[sidebar.lead.city, sidebar.lead.state].filter(Boolean).join(", ") || "Cidade não informada"}</span>
          </div>
        </div>
      </div>

      {/* Interest */}
      <div className="p-5 border-b">
        <h3 className="text-[11px] font-semibold uppercase tracking-widest text-muted-foreground mb-3">
          Interesse detectado
        </h3>
        <div className="flex items-center gap-3 p-3 rounded-xl bg-background border">
          <div className="h-9 w-9 rounded-lg bg-primary/15 flex items-center justify-center flex-shrink-0">
            <Car className="h-4 w-4 text-success-foreground" />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-medium text-foreground">{interestLabel}</p>
            <p className="text-xs text-muted-foreground">{sidebar.journey_stage}</p>
          </div>
        </div>
      </div>

      {/* Phases */}
      <div className="p-5 border-b">
        <h3 className="text-[11px] font-semibold uppercase tracking-widest text-muted-foreground mb-3">
          Fase do atendimento
        </h3>
        <div className="space-y-0">
          {sidebar.phases.map((phase, i) => (
            <div key={phase.label} className="flex items-start gap-3 relative">
              {/* Vertical line */}
              {i < sidebar.phases.length - 1 && (
                <div className={`absolute left-[9px] top-5 w-px h-full ${phase.done ? "bg-primary" : "bg-border"}`} />
              )}
              {/* Dot */}
              <div className={`relative z-10 mt-0.5 h-[18px] w-[18px] rounded-full flex items-center justify-center flex-shrink-0 ${
                phase.done
                  ? "bg-primary"
                  : phase.active
                  ? "bg-primary/30 ring-2 ring-primary/40"
                  : "bg-secondary border"
              }`}>
                {phase.done && <CheckCircle2 className="h-3 w-3 text-primary-foreground" />}
                {phase.active && <div className="h-2 w-2 rounded-full bg-success-foreground" />}
              </div>
              <p className={`text-sm pb-4 ${
                phase.done
                  ? "text-foreground font-medium"
                  : phase.active
                  ? "text-foreground font-semibold"
                  : "text-muted-foreground"
              }`}>
                {phase.label}
              </p>
            </div>
          ))}
        </div>
      </div>

      <div className="p-5 flex-1">
        <Tabs defaultValue="overview" className="w-full">
          <TabsList className="grid w-full grid-cols-3">
            <TabsTrigger value="overview">Visão</TabsTrigger>
            <TabsTrigger value="costs">Custos</TabsTrigger>
            <TabsTrigger value="logs">Logs</TabsTrigger>
          </TabsList>

          <TabsContent value="overview" className="space-y-5">
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-widest text-muted-foreground mb-3">
                Próximos passos
              </h3>
              <div className="space-y-2">
                {sidebar.next_steps.map((step) => (
                  <div key={step} className="flex items-center gap-2 p-2.5 rounded-lg bg-background border text-sm text-foreground">
                    <ChevronRight className="h-3.5 w-3.5 text-muted-foreground flex-shrink-0" />
                    {step}
                  </div>
                ))}
              </div>
            </div>

            {(maestro || scheduling || processing) && (
              <div className="space-y-3">
                <h3 className="text-[11px] font-semibold uppercase tracking-widest text-muted-foreground">
                  Motor
                </h3>
                {maestro && (
                  <div className="rounded-xl border bg-background p-3 space-y-1.5">
                    <div className="flex items-center gap-2 text-xs font-medium text-foreground">
                      <img src="/favIcon.png" alt="Logo do AutoPré" className="h-3.5 w-3.5 object-contain" />
                      {maestro.command}
                    </div>
                    <p className="text-xs text-muted-foreground">{maestro.reason}</p>
                  </div>
                )}
                {scheduling && schedulingStatus !== "NOT_STARTED" && (
                  <div className="rounded-xl border bg-background p-3 space-y-1">
                    <p className="text-xs font-medium text-foreground">Agendamento</p>
                    <p className="text-xs text-muted-foreground">Status: {schedulingStatus}</p>
                    {scheduling.preferred_store && (
                      <p className="text-xs text-muted-foreground">Loja: {scheduling.preferred_store}</p>
                    )}
                    {scheduling.preferred_slot && (
                      <p className="text-xs text-muted-foreground">Horário: {scheduling.preferred_slot}</p>
                    )}
                  </div>
                )}
                {processing && (
                  <div className="rounded-xl border bg-background p-3 space-y-1">
                    <p className="text-xs font-medium text-foreground">Pipeline</p>
                    <p className="text-xs text-muted-foreground">Status: {processing.status}</p>
                  </div>
                )}
              </div>
            )}
          </TabsContent>

          <TabsContent value="costs" className="space-y-3">
            <div className="rounded-xl border bg-background p-4">
              <p className="text-[11px] font-semibold uppercase tracking-widest text-muted-foreground">Custo total</p>
              <p className="mt-2 text-2xl font-semibold text-foreground">
                {currencyFormatter.format(diagnostics?.total_cost_usd ?? 0)}
              </p>
              <div className="mt-3 grid grid-cols-2 gap-3 text-xs text-muted-foreground">
                <div>
                  <p>Input tokens</p>
                  <p className="text-sm font-medium text-foreground">{diagnostics?.total_input_tokens ?? 0}</p>
                </div>
                <div>
                  <p>Output tokens</p>
                  <p className="text-sm font-medium text-foreground">{diagnostics?.total_output_tokens ?? 0}</p>
                </div>
              </div>
            </div>

            <div className="space-y-2">
              {(diagnostics?.costs_by_agent ?? []).length === 0 && (
                <div className="rounded-xl border bg-background p-3 text-xs text-muted-foreground">
                  Ainda não há consumo de IA registrado.
                </div>
              )}
              {(diagnostics?.costs_by_agent ?? []).map((entry) => (
                <div key={`${entry.agent_name}-${entry.model}`} className="rounded-xl border bg-background p-3">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-medium text-foreground">{entry.agent_name}</p>
                      <p className="text-xs text-muted-foreground">{entry.model || "modelo não informado"}</p>
                    </div>
                    <p className="text-sm font-semibold text-foreground">
                      {currencyFormatter.format(entry.estimated_cost_usd)}
                    </p>
                  </div>
                  <div className="mt-2 flex gap-4 text-xs text-muted-foreground">
                    <span>In: {entry.input_tokens}</span>
                    <span>Out: {entry.output_tokens}</span>
                  </div>
                </div>
              ))}
            </div>
          </TabsContent>

          <TabsContent value="logs" className="space-y-2">
            {(diagnostics?.logs ?? []).length === 0 && (
              <div className="rounded-xl border bg-background p-3 text-xs text-muted-foreground">
                Ainda não há logs do motor.
              </div>
            )}
            {(diagnostics?.logs ?? []).map((log) => (
              <div key={log.id} className="rounded-xl border bg-background p-3 space-y-1.5">
                <div className="flex items-center justify-between gap-3">
                  <p className="text-sm font-medium text-foreground">{log.agent_name}</p>
                  <span className="text-[11px] text-muted-foreground">{log.status}</span>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  {dateTimeFormatter.format(new Date(log.created_at))}
                  {log.model ? ` · ${log.model}` : ""}
                  {typeof log.latency_ms === "number" ? ` · ${log.latency_ms} ms` : ""}
                </p>
                {log.summary && <p className="text-xs text-foreground">{log.summary}</p>}
                {log.error && <p className="text-xs text-destructive">{log.error}</p>}
                <p className="text-[11px] text-muted-foreground">
                  Tokens {log.input_tokens}/{log.output_tokens} · {currencyFormatter.format(log.estimated_cost_usd)}
                </p>
              </div>
            ))}
          </TabsContent>
        </Tabs>
      </div>

      {/* Quick stats */}
      <div className="p-5 border-t">
        <div className="grid grid-cols-3 gap-3 text-center">
          <div>
            <p className="text-lg font-semibold text-foreground">{sidebar.stats.message_count}</p>
            <p className="text-[11px] text-muted-foreground">Msgs</p>
          </div>
          <div>
            <p className="text-lg font-semibold text-foreground">{sidebar.stats.elapsed_label}</p>
            <p className="text-[11px] text-muted-foreground">Tempo</p>
          </div>
          <div>
            <p className="text-lg font-semibold text-foreground">{sidebar.stats.channel_label}</p>
            <p className="text-[11px] text-muted-foreground">Canal</p>
          </div>
        </div>
      </div>
    </aside>
  );
};

export default ConversationSidebar;
