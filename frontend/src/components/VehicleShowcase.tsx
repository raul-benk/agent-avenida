import { CarFront, Gauge, Palette, Tag } from "lucide-react";
import type { VehicleShowcasePayload } from "@/lib/chat-types";

interface VehicleShowcaseProps {
  showcase: VehicleShowcasePayload;
}

const currencyFormatter = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
});

const reasonLabels: Record<string, string> = {
  modelo_compativel: "Modelo compatível",
  alternativa_semelhante: "Alternativa semelhante",
  faixa_de_preco: "Faixa de preço",
};

const VehicleShowcase = ({ showcase }: VehicleShowcaseProps) => {
  return (
    <div className="rounded-[28px] border bg-card p-5 shadow-sm space-y-4">
      <div className="space-y-1">
        <p className="text-sm font-semibold text-foreground">{showcase.headline}</p>
        {showcase.follow_up_question && (
          <p className="text-sm text-muted-foreground">{showcase.follow_up_question}</p>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        {showcase.items.map((item) => (
          <article
            key={item.id}
            className="group rounded-3xl border border-border/80 bg-gradient-to-br from-background via-background to-secondary/30 p-4 shadow-sm transition-transform duration-200 hover:-translate-y-0.5"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-sm font-semibold text-foreground">{item.title}</p>
                {item.version && (
                  <p className="mt-1 text-xs text-muted-foreground line-clamp-2">{item.version}</p>
                )}
              </div>
              <div className="rounded-2xl bg-primary/10 p-2 text-primary">
                <CarFront className="h-4 w-4" />
              </div>
            </div>

            <div className="mt-4 flex items-baseline justify-between gap-3">
              <p className="text-xl font-semibold text-foreground">
                {item.price_brl != null ? currencyFormatter.format(item.price_brl) : "Preço sob consulta"}
              </p>
              {item.year && (
                <span className="rounded-full bg-secondary px-2.5 py-1 text-[11px] font-medium text-muted-foreground">
                  {item.year}
                </span>
              )}
            </div>

            <div className="mt-4 grid grid-cols-2 gap-2 text-xs text-muted-foreground">
              <div className="rounded-2xl border bg-background/70 p-3">
                <div className="flex items-center gap-2">
                  <Gauge className="h-3.5 w-3.5" />
                  <span>{item.km != null ? `${item.km.toLocaleString("pt-BR")} km` : "KM não informado"}</span>
                </div>
              </div>
              <div className="rounded-2xl border bg-background/70 p-3">
                <div className="flex items-center gap-2">
                  <Palette className="h-3.5 w-3.5" />
                  <span>{item.color || "Cor não informada"}</span>
                </div>
              </div>
            </div>

            {(item.category || item.match_reason) && (
              <div className="mt-3 flex flex-wrap gap-2">
                {item.category && (
                  <span className="rounded-full bg-primary/10 px-2.5 py-1 text-[11px] font-medium text-primary">
                    {item.category}
                  </span>
                )}
                {item.match_reason && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-secondary px-2.5 py-1 text-[11px] font-medium text-muted-foreground">
                    <Tag className="h-3 w-3" />
                    {reasonLabels[item.match_reason] || item.match_reason.replaceAll("_", " ")}
                  </span>
                )}
              </div>
            )}
          </article>
        ))}
      </div>
    </div>
  );
};

export default VehicleShowcase;
