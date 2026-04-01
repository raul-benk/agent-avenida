from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any


class AMCKnowledgeService:
    TRADE_REQUIRED_FIELDS = (
        "current_vehicle_model",
        "current_vehicle_year",
        "current_vehicle_km",
    )
    MODEL_ALIASES = {
        "crv": "Honda CR-V LX",
        "cr-v": "Honda CR-V LX",
        "cr v": "Honda CR-V LX",
        "ecosport": "Ford EcoSport FSL",
        "ford ka": "Ford KA SE",
        "ka": "Ford KA SE",
        "hb20": "Hyundai HB20",
        "onix": "Chevrolet Onix",
        "tracker": "Chevrolet Tracker",
        "fit": "Honda Fit LXL",
        "celta": "Chevrolet Celta",
    }
    CATEGORY_QUERY_HINTS = {
        "suv": "SUV",
        "hatch": "Hatch",
        "sedan": "Sedan",
        "sed.": "Sedan",
        "pickup": "Pickup",
        "picape": "Pickup",
        "utilitario": "Utilitario",
        "utilitário": "Utilitario",
        "van": "Utilitario",
        "monovolume": "Monovolume",
    }
    MODEL_CATEGORY_HINTS = {
        "tracker": "SUV",
        "ecosport": "SUV",
        "cr-v": "SUV",
        "crv": "SUV",
        "hb20": "Hatch",
        "onix": "Hatch",
        "ka": "Hatch",
        "mobi": "Hatch",
        "celta": "Hatch",
        "fit": "Hatch",
        "meriva": "Monovolume",
        "fiesta sed": "Sedan",
    }
    NEGOTIATION_PATTERNS = {
        "Financiamento": ("financiamento", "financiar", "financiado", "financiada", "sem entrada"),
        "Consorcio": ("consorcio", "carta de credito"),
        "Cartao de Credito": ("cartao", "credito", "parcelado", "parcelar"),
        "A Vista": ("a vista", "avista", "pix", "ted", "transferencia"),
        "Troca": ("troca", "trocar", "usado na troca", "dar na troca"),
    }
    TRADE_VEHICLE_PATTERNS = (
        re.compile(r"\b(?:tenho|possuo|estou com)\s+(?:um|uma)\s+([a-z0-9][a-z0-9\s\-\/]{1,40})", re.IGNORECASE),
        re.compile(r"\bmeu\s+carro\s+(?:e|é)\s+([a-z0-9][a-z0-9\s\-\/]{1,40})", re.IGNORECASE),
    )
    TRADE_NON_MODEL_TOKENS = {
        "carro",
        "veiculo",
        "veiculos",
        "usado",
        "entrada",
        "troca",
        "km",
        "quilometragem",
        "quilometros",
    }
    TRADE_MECHANICAL_HINTS = {
        "BOA": ("mecanica boa", "mecanica ok", "motor bom", "motor ok", "revisado", "revisada", "sem problema"),
        "REGULAR": ("mecanica regular", "motor regular"),
        "RUIM": ("mecanica ruim", "motor ruim", "motor falhando", "com problema no motor"),
    }
    TRADE_BODY_HINTS = {
        "BOA": ("lataria boa", "lataria ok", "sem avaria", "sem detalhe"),
        "REGULAR": ("lataria regular", "alguns detalhes", "detalhes de lataria"),
        "RUIM": ("lataria ruim", "batido", "batida", "amassado", "amassada"),
    }
    TRADE_DOCUMENTATION_HINTS = {
        "EM_DIA": ("documentacao em dia", "documentacao ok", "doc em dia", "doc ok", "documento em dia"),
        "PENDENTE": ("documentacao pendente", "doc pendente", "documentacao atrasada", "doc atrasado"),
    }
    QUESTION_HINTS = ("?", "como", "qual", "quais", "onde", "quando", "aceitam", "fazem", "tem", "trabalham")
    PRICE_PATTERN = re.compile(
        r"(?:ate|até|por|na faixa de|faixa de|maximo|max|menos de)\s*r?\$?\s*([\d\.,]+)\s*(mil)?",
        re.IGNORECASE,
    )
    SIMPLE_NAME_PATTERNS = (
        re.compile(r"\bme chamo\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'\- ]{1,40})", re.IGNORECASE),
        re.compile(r"\bmeu nome e\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'\- ]{1,40})", re.IGNORECASE),
        re.compile(r"\bsou o\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'\- ]{1,40})", re.IGNORECASE),
        re.compile(r"\bsou a\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'\- ]{1,40})", re.IGNORECASE),
    )
    KNOWN_COLORS = {
        "branca",
        "branco",
        "preta",
        "preto",
        "prata",
        "cinza",
        "vermelha",
        "vermelho",
        "verde",
        "azul",
        "marrom",
        "bege",
    }
    STOPWORDS = {
        "de",
        "do",
        "da",
        "das",
        "dos",
        "e",
        "o",
        "a",
        "os",
        "as",
        "um",
        "uma",
        "para",
        "por",
        "com",
        "sem",
        "que",
        "qual",
        "quais",
        "onde",
        "quando",
        "como",
        "tem",
        "tenho",
        "quero",
        "gostaria",
        "procuro",
        "algo",
        "algum",
        "alguma",
        "veiculo",
        "carro",
        "voces",
        "vocês",
        "loja",
        "avenida",
        "veiculos",
        "veículos",
    }

    def __init__(self) -> None:
        backend_root = Path(__file__).resolve().parents[2]
        repo_root = backend_root.parent
        self.runtime_path = backend_root / "chunks" / "avenida"
        self.context_path = repo_root / "context" / "avenida"
        self.faq_path = self._resolve_source_path(
            runtime_relative="faq/faq-avenida-veiculos.txt",
            context_relative="faq/faq-avenida-veiculos.txt",
        )
        self.inventory_path = self._resolve_source_path(
            runtime_relative="stock/base-veiculos-avenida.json",
            context_relative="estoque/base-veiculos-avenida.json",
        )

    def _resolve_source_path(self, *, runtime_relative: str, context_relative: str) -> Path:
        runtime_candidate = self.runtime_path / runtime_relative
        if runtime_candidate.exists():
            return runtime_candidate
        return self.context_path / context_relative

    def default_state(self) -> dict[str, Any]:
        return {
            "name_request_attempted": False,
            "negotiation_method": None,
            "visit_interest": None,
            "visit_mode": None,
            "visit_offer_made": False,
            "ready_for_handoff": False,
            "handoff_reason": None,
            "inventory_query_handled": None,
            "vehicle_query": {
                "raw_query": None,
                "model_query": None,
                "brand_query": None,
                "category_query": None,
                "budget_max_brl": None,
                "query_mode": None,
                "browse_inventory": False,
            },
            "inventory": {
                "should_present": False,
                "presentation_mode": None,
                "exact_match_found": False,
                "matched_count": 0,
                "matched_vehicles": [],
            },
            "faq": {
                "matched_count": 0,
                "matched_entries": [],
                "unknown_topic_attempts": 0,
                "last_unanswered_question": None,
            },
        }

    def extract_name(self, text: str) -> str | None:
        for pattern in self.SIMPLE_NAME_PATTERNS:
            match = pattern.search(text)
            if not match:
                continue
            candidate = " ".join(match.group(1).strip().split())
            words = [word for word in candidate.split() if word]
            if not words:
                continue
            if len(words) > 3:
                words = words[:3]
            return " ".join(word.capitalize() for word in words)
        return None

    def extract_negotiation_method(self, text: str) -> str | None:
        normalized = self._normalize(text)
        for label, tokens in self.NEGOTIATION_PATTERNS.items():
            if any(token in normalized for token in tokens):
                return label
        if self._looks_like_trade_signal(text):
            return "Troca"
        return None

    def extract_trade_details(self, text: str, *, previous_trade: dict[str, Any] | None = None) -> dict[str, Any]:
        previous_trade = previous_trade or {}
        previous_detected = bool(previous_trade.get("detected"))
        explicit_trade_signal = self._looks_like_trade_signal(text)
        model = self._extract_trade_vehicle_model(text) or previous_trade.get("current_vehicle_model")
        year = self._extract_trade_vehicle_year(text) or previous_trade.get("current_vehicle_year")
        km = self._extract_trade_vehicle_km(text)
        if km is None:
            km = previous_trade.get("current_vehicle_km")
        mechanical_condition = self._extract_trade_mechanical_condition(text) or previous_trade.get("mechanical_condition")
        body_condition = self._extract_trade_body_condition(text) or previous_trade.get("body_condition")
        documentation_status = self._extract_trade_documentation_status(text) or previous_trade.get("documentation_status")

        if year and not model and not previous_trade.get("current_vehicle_model") and not explicit_trade_signal and not previous_detected:
            year = previous_trade.get("current_vehicle_year")

        current_vehicle = previous_trade.get("current_vehicle")
        if model and year:
            current_vehicle = f"{model} {year}"
        elif model:
            current_vehicle = model

        detected = bool(previous_detected or explicit_trade_signal or model)
        if not detected and km is not None and (previous_detected or explicit_trade_signal):
            detected = True

        missing_fields: list[str] = []
        if detected:
            if not model:
                missing_fields.append("current_vehicle_model")
            if not year:
                missing_fields.append("current_vehicle_year")
            if not km:
                missing_fields.append("current_vehicle_km")

        return {
            "detected": detected,
            "current_vehicle": current_vehicle,
            "current_vehicle_model": model,
            "current_vehicle_year": year,
            "current_vehicle_km": km,
            "mechanical_condition": mechanical_condition,
            "body_condition": body_condition,
            "documentation_status": documentation_status,
            "missing_fields": missing_fields,
            "required_fields_collected": detected and not missing_fields,
        }

    def infer_visit_interest(self, text: str) -> str | None:
        normalized = self._normalize(text)
        accepted_tokens = (
            "quero visitar",
            "quero ver de perto",
            "quero agendar",
            "podemos agendar",
            "posso passar",
            "consigo ir",
            "aceito visitar",
            "quero fazer uma visita",
            "test drive",
            "agendar visita",
            "agendar uma visita",
            "video chamada",
            "videochamada",
            "chamada de video",
            "agendar video",
            "marcar video",
            "dar uma passada",
            "posso dar",
            "passada ai",
            "passada la",
            "passar ai",
            "passar la",
            "ir ate ai",
            "ir ate la",
            "ir la",
            "ir ai",
            "quero ir",
            "vou ate",
            "vou la",
            "vou ai",
        )
        # "continuar pelo whatsapp" / "por aqui mesmo" = sem agendamento, escalona para vendedor
        declined_tokens = (
            "nao quero visitar",
            "nao consigo ir",
            "prefiro online",
            "sem visita",
            "nao quero ir",
            "continuar pelo whatsapp",
            "continuar aqui",
            "por aqui mesmo",
            "pelo whatsapp mesmo",
            "aqui mesmo",
            "negociacao por aqui",
            "continuar a negociacao aqui",
            "continuar no whatsapp",
        )
        if any(token in normalized for token in declined_tokens):
            return "DECLINED"
        if any(token in normalized for token in accepted_tokens):
            return "ACCEPTED"
        return None

    def infer_visit_mode(self, text: str) -> str | None:
        normalized = self._normalize(text)
        # Tokens específicos para chamada de vídeo — não usar "video" isolado pois
        # aparece em outros contextos ("posso ver um vídeo do carro?")
        video_tokens = (
            "video chamada",
            "videochamada",
            "chamada de video",
            "agendar video",
            "marcar video",
            "google meet",
            "meet",
        )
        visit_tokens = (
            "visita",
            "showroom",
            "presencial",
            "ir na loja",
            "passar na loja",
            "na loja",
            "passada",
            "passar ai",
            "passar la",
            "dar uma passada",
            "ir la",
            "ir ai",
            "ir ate ai",
            "ir ate la",
        )
        if any(token in normalized for token in video_tokens):
            return "VIDEO_CALL"
        if any(token in normalized for token in visit_tokens):
            return "VISIT"
        return None

    def infer_vehicle_query(
        self,
        text: str,
        *,
        previous_query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        normalized = self._normalize(text)
        previous_query = previous_query or {}
        browse_inventory = self._looks_like_browse_request(normalized)
        budget_max = self._extract_budget_max(text) or previous_query.get("budget_max_brl")
        model_query = self._extract_model_query(normalized) or previous_query.get("model_query")
        brand_query = self._extract_brand_query(normalized) or previous_query.get("brand_query")
        category_query = None if model_query else (self._extract_category_query(normalized) or previous_query.get("category_query"))
        raw_query = None
        query_mode = previous_query.get("query_mode")

        if model_query:
            raw_query = model_query
            query_mode = "model"
        elif brand_query:
            raw_query = brand_query
            query_mode = "brand"
        elif category_query:
            raw_query = category_query
            query_mode = "category"
        elif budget_max is not None:
            raw_query = f"ate {int(budget_max)}"
            query_mode = "budget"
        elif browse_inventory:
            raw_query = "catalogo"
            query_mode = "browse"

        return {
            "raw_query": raw_query,
            "model_query": model_query,
            "brand_query": brand_query,
            "category_query": category_query,
            "budget_max_brl": budget_max,
            "query_mode": query_mode,
            "browse_inventory": browse_inventory,
        }

    def search_inventory(
        self,
        *,
        model_query: str | None,
        brand_query: str | None,
        category_query: str | None,
        budget_max_brl: float | None,
        browse_inventory: bool = False,
        limit: int = 4,
    ) -> dict[str, Any]:
        vehicles = self._load_inventory()
        if not model_query and not brand_query and not category_query and budget_max_brl is None and not browse_inventory:
            return {
                "presentation_mode": None,
                "exact_match_found": False,
                "matched_count": 0,
                "matched_vehicles": [],
                "should_present": False,
            }

        requested_category = category_query or self._infer_category_from_model_query(model_query)
        if model_query:
            exact_matches = [vehicle for vehicle in vehicles if self._is_direct_model_match(vehicle, model_query)]
            if exact_matches:
                exact_matches.sort(key=lambda vehicle: (vehicle["price_brl"] or float("inf"), vehicle["km"] or float("inf")))
                return {
                    "presentation_mode": "direct_match",
                    "exact_match_found": True,
                    "matched_count": len(exact_matches),
                    "matched_vehicles": [
                        self._vehicle_card(vehicle, model_query=model_query, brand_query=brand_query, category_query=requested_category, budget_max_brl=budget_max_brl)
                        for vehicle in exact_matches[:limit]
                    ],
                    "should_present": True,
                }

        ranked: list[tuple[int, dict[str, Any]]] = []

        for vehicle in vehicles:
            score = 0

            if model_query:
                model_tokens = self._tokenize(model_query)
                if model_tokens and all(token in vehicle["search_blob"] for token in model_tokens):
                    score += 120
                elif model_tokens and any(token in vehicle["search_blob"] for token in model_tokens):
                    score += 70

            if brand_query and self._normalize(vehicle["brand"]) == self._normalize(brand_query):
                score += 60

            if requested_category and vehicle["category"] == requested_category:
                score += 45

            if budget_max_brl is not None and vehicle["price_brl"] is not None:
                if vehicle["price_brl"] <= budget_max_brl:
                    score += 55
                    score += max(0, int((budget_max_brl - vehicle["price_brl"]) / 1000))
                else:
                    score -= min(40, int((vehicle["price_brl"] - budget_max_brl) / 1000))

            if browse_inventory:
                score += 20

            if score <= 0:
                continue
            ranked.append((score, vehicle))

        ranked.sort(key=lambda item: (item[0], -(item[1]["price_brl"] or 0)), reverse=True)
        matched_vehicles = [
            self._vehicle_card(
                vehicle,
                model_query=model_query,
                brand_query=brand_query,
                category_query=requested_category,
                budget_max_brl=budget_max_brl,
            )
            for _, vehicle in ranked[:limit]
        ]

        presentation_mode = None
        if model_query and matched_vehicles:
            presentation_mode = "alternatives"
        elif brand_query and matched_vehicles:
            presentation_mode = "brand"
        elif requested_category and matched_vehicles:
            presentation_mode = "category"
        elif budget_max_brl is not None and matched_vehicles:
            presentation_mode = "budget"
        elif browse_inventory and matched_vehicles:
            presentation_mode = "browse"

        return {
            "presentation_mode": presentation_mode,
            "exact_match_found": False,
            "matched_count": len(ranked),
            "matched_vehicles": matched_vehicles,
            "should_present": bool(matched_vehicles),
        }

    def search_faq(self, text: str, *, limit: int = 3) -> list[dict[str, Any]]:
        tokens = [token for token in self._tokenize(text) if token not in self.STOPWORDS]
        if not tokens:
            return []

        ranked: list[tuple[int, dict[str, Any]]] = []
        token_counter = Counter(tokens)
        for entry in self._load_faq():
            score = 0
            for token, weight in token_counter.items():
                if token in entry["search_blob"]:
                    score += weight * 2
            if score == 0:
                continue
            if any(token in entry["topic_blob"] for token in tokens):
                score += 3
            ranked.append((score, entry))

        ranked.sort(key=lambda item: item[0], reverse=True)
        return [entry for _, entry in ranked[:limit]]

    def should_mark_unknown_topic(self, text: str, *, faq_matches: list[dict[str, Any]], inventory_matches: list[dict[str, Any]]) -> bool:
        normalized = self._normalize(text)
        if not normalized:
            return False
        if faq_matches or inventory_matches:
            return False
        if self.extract_negotiation_method(text):
            return False
        if self._extract_model_query(normalized) or self._extract_category_query(normalized) or self._extract_budget_max(text):
            return False
        return any(hint in normalized for hint in self.QUESTION_HINTS)

    @lru_cache
    def _load_faq(self) -> list[dict[str, Any]]:
        raw = self.faq_path.read_text(encoding="utf-8")
        entries: list[dict[str, Any]] = []
        current_topic = "FAQ"
        current_question: str | None = None
        current_answer: list[str] = []

        def flush() -> None:
            nonlocal current_question, current_answer
            if not current_question:
                return
            answer = " ".join(line.strip() for line in current_answer if line.strip()).strip()
            if not answer:
                current_question = None
                current_answer = []
                return
            entries.append(
                {
                    "id": self._slugify(f"{current_topic}-{current_question}"),
                    "topic": current_topic,
                    "question": current_question,
                    "answer": answer,
                    "search_blob": self._normalize(f"{current_topic} {current_question} {answer}"),
                    "topic_blob": self._normalize(current_topic),
                }
            )
            current_question = None
            current_answer = []

        for raw_line in raw.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("## "):
                flush()
                current_topic = line[3:].strip()
                continue
            if line.startswith("### "):
                flush()
                current_question = line[4:].strip()
                continue
            if line.startswith(">"):
                continue
            if line.startswith("**Foco:**"):
                continue
            if current_question:
                current_answer.append(line.replace("**", ""))

        flush()
        return entries

    @lru_cache
    def _load_inventory(self) -> list[dict[str, Any]]:
        raw_data = json.loads(self.inventory_path.read_text(encoding="utf-8"))
        vehicles: list[dict[str, Any]] = []
        for entry in raw_data.get("veiculos", []):
            marca = str(entry.get("marca", "")).strip()
            raw_model = str(entry.get("modelo", "")).strip()
            color = self._extract_color(raw_model)
            model_without_color = self._remove_color_suffix(raw_model)
            model_base = self._extract_model_base(model_without_color)
            category = self._infer_category(f"{marca} {model_without_color}")
            version = model_without_color
            year = str(entry.get("ano_fabricacao_modelo") or "").strip() or None
            raw_price = entry.get("preco_avista_brl")
            price_brl = float(raw_price) if raw_price not in (None, 0, 0.0, "0") else None
            raw_km = entry.get("km")
            km = int(raw_km) if raw_km not in (None, 0, 0.0, "0") else None
            safe_id = self._slugify(f"{marca}-{model_without_color}-{year}-{km or 'na'}-{price_brl or 'na'}")

            vehicles.append(
                {
                    "id": safe_id,
                    "brand": marca,
                    "title": f"{marca} {model_base}".strip(),
                    "model_base": model_base,
                    "version": version,
                    "year": year,
                    "km": km,
                    "price_brl": price_brl,
                    "color": color,
                    "category": category,
                    "search_blob": self._normalize(f"{marca} {model_without_color} {category}"),
                    "compact_blob": self._compact(f"{marca} {model_without_color} {category}"),
                }
            )
        return vehicles

    def _vehicle_card(
        self,
        vehicle: dict[str, Any],
        *,
        model_query: str | None,
        brand_query: str | None,
        category_query: str | None,
        budget_max_brl: float | None,
    ) -> dict[str, Any]:
        match_reason = "opcao_disponivel"
        if model_query:
            model_tokens = self._tokenize(model_query)
            if self._is_direct_model_match(vehicle, model_query) or (model_tokens and all(token in vehicle["search_blob"] for token in model_tokens)):
                match_reason = "modelo_compativel"
            else:
                match_reason = "alternativa_semelhante"
        elif brand_query:
            match_reason = f"marca_{self._slugify(brand_query)}"
        elif category_query:
            match_reason = f"categoria_{self._slugify(category_query)}"
        elif budget_max_brl is not None:
            match_reason = "faixa_de_preco"

        return {
            "id": vehicle["id"],
            "title": vehicle["title"],
            "version": vehicle["version"],
            "year": vehicle["year"],
            "km": vehicle["km"],
            "price_brl": vehicle["price_brl"],
            "color": vehicle["color"],
            "category": vehicle["category"],
            "match_reason": match_reason,
        }

    def _extract_model_query(self, normalized: str) -> str | None:
        compact_query = self._compact(normalized)
        for alias, canonical in self.MODEL_ALIASES.items():
            if self._compact(alias) in compact_query:
                return canonical

        inventory = self._load_inventory()
        candidates: list[tuple[int, str]] = []
        query_tokens = self._tokenize(normalized)
        for vehicle in inventory:
            title_normalized = self._normalize(vehicle["title"])
            model_base_normalized = self._normalize(vehicle["model_base"])
            compact_title = vehicle["compact_blob"]
            score = 0
            if title_normalized in normalized:
                score = max(score, len(title_normalized))
            if model_base_normalized in normalized:
                score = max(score, len(model_base_normalized))
            if compact_title and compact_title in compact_query:
                score = max(score, 60)
            title_tokens = set(self._tokenize(title_normalized))
            model_tokens = set(self._tokenize(model_base_normalized))
            title_overlap = len(set(query_tokens) & title_tokens)
            model_overlap = len(set(query_tokens) & model_tokens)
            if title_overlap >= 2:
                score = max(score, 30 + title_overlap)
            if model_overlap >= 1 and len(model_tokens) <= 2:
                score = max(score, 20 + model_overlap)
            if score:
                candidates.append((score, vehicle["title"]))

        if not candidates:
            return None

        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]

    def _extract_category_query(self, normalized: str) -> str | None:
        for token, category in self.CATEGORY_QUERY_HINTS.items():
            if token in normalized:
                return category
        return None

    def _extract_brand_query(self, normalized: str) -> str | None:
        for brand in self._available_brands():
            if self._normalize(brand) in normalized:
                return brand
        return None

    def _infer_category(self, text: str) -> str:
        normalized = self._normalize(text)
        for token, category in self.CATEGORY_QUERY_HINTS.items():
            if token in normalized:
                return category
        for token, category in self.MODEL_CATEGORY_HINTS.items():
            if token in normalized:
                return category
        return "Outros"

    def _infer_category_from_model_query(self, model_query: str | None) -> str | None:
        if not model_query:
            return None
        normalized = self._normalize(model_query)
        for vehicle in self._load_inventory():
            if self._normalize(vehicle["title"]) == normalized or self._normalize(vehicle["model_base"]) == normalized:
                return vehicle["category"]
        return self._infer_category(model_query)

    def _extract_budget_max(self, text: str) -> float | None:
        match = self.PRICE_PATTERN.search(text)
        if not match:
            return None
        raw_number = match.group(1).replace(".", "").replace(",", ".")
        try:
            value = float(raw_number)
        except ValueError:
            return None
        if match.group(2):
            value *= 1000
        if value < 1000:
            value *= 1000
        return value

    def _extract_color(self, raw_model: str) -> str | None:
        if not raw_model:
            return None
        last_token = raw_model.split()[-1].strip("().")
        normalized = self._normalize(last_token)
        if normalized in self.KNOWN_COLORS:
            return last_token.capitalize()
        return None

    def _remove_color_suffix(self, raw_model: str) -> str:
        if not raw_model:
            return raw_model
        parts = raw_model.split()
        if not parts:
            return raw_model
        last_token = self._normalize(parts[-1].strip("()."))
        if last_token in self.KNOWN_COLORS:
            return " ".join(parts[:-1]).strip()
        return raw_model

    def _extract_model_base(self, model_without_color: str) -> str:
        if not model_without_color:
            return model_without_color
        parts = model_without_color.split()
        if not parts:
            return model_without_color
        base_parts: list[str] = []
        for part in parts:
            normalized = self._normalize(part)
            if re.search(r"\d", normalized) and base_parts:
                break
            if normalized in {"flex", "aut", "automatico", "automatica", "turbo", "joye", "joy", "like", "premier"} and base_parts:
                break
            base_parts.append(part)
            if len(base_parts) >= 2 and len(base_parts[0]) > 2:
                break
        return " ".join(base_parts).strip() or model_without_color

    def _normalize(self, text: str) -> str:
        ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
        return " ".join(ascii_text.lower().split())

    def _tokenize(self, text: str) -> list[str]:
        return [token for token in re.findall(r"[a-z0-9]+", self._normalize(text)) if token]

    def _slugify(self, text: str) -> str:
        return "-".join(self._tokenize(text))

    def _compact(self, text: str) -> str:
        return "".join(self._tokenize(text))

    def _available_brands(self) -> list[str]:
        return sorted({vehicle["brand"] for vehicle in self._load_inventory()})

    def _looks_like_browse_request(self, normalized: str) -> bool:
        browse_tokens = (
            "o que tem ai",
            "o que tem aí",
            "o que voces tem",
            "o que vocês tem",
            "me mostra o estoque",
            "quais carros voces tem",
            "quais carros vocês tem",
        )
        return any(token in normalized for token in browse_tokens)

    def _is_direct_model_match(self, vehicle: dict[str, Any], model_query: str) -> bool:
        compact_query = self._compact(model_query)
        return compact_query in {self._compact(vehicle["title"]), self._compact(vehicle["model_base"]), vehicle["compact_blob"]}

    def _looks_like_trade_signal(self, text: str) -> bool:
        normalized = self._normalize(text)
        if "troca" in normalized:
            return True
        if "entrada" in normalized and any(token in normalized for token in ("carro", "veiculo", "veículo", "usado")):
            return True
        if re.search(r"\b(?:tenho|possuo|estou com)\s+(?:um|uma)\s+[a-z0-9]{2,}", normalized):
            return True
        if re.search(r"\bmeu\s+carro\s+(?:e|é)\s+[a-z0-9]{2,}", normalized):
            return True
        return False

    def _extract_trade_vehicle_model(self, text: str) -> str | None:
        normalized = self._normalize(text)
        for pattern in self.TRADE_VEHICLE_PATTERNS:
            match = pattern.search(normalized)
            if not match:
                continue
            candidate = match.group(1).strip()
            candidate = re.split(r"(?:,|;|\.|\bcom\b|\bta\b|\bestou\b|\best[aá]\b)", candidate, maxsplit=1)[0].strip()
            candidate = re.sub(r"\b\d{2}\s*/\s*\d{2}\b", " ", candidate)
            candidate = re.sub(r"\b(19[7-9]\d|20[0-3]\d)\b", " ", candidate)
            tokens = [token for token in re.findall(r"[a-z0-9]+", candidate) if token not in self.TRADE_NON_MODEL_TOKENS]
            if not tokens:
                continue
            if len(tokens) > 4:
                tokens = tokens[:4]
            return " ".join(token.upper() if len(token) <= 2 else token.capitalize() for token in tokens)
        return None

    def _extract_trade_vehicle_year(self, text: str) -> int | None:
        normalized = self._normalize(text)
        year_match = re.search(r"\b(19[7-9]\d|20[0-3]\d)\b", normalized)
        if year_match:
            return int(year_match.group(1))
        two_digit_match = re.search(r"\b(\d{2})\s*/\s*(\d{2})\b", normalized)
        if not two_digit_match:
            return None
        suffix = int(two_digit_match.group(2))
        return 2000 + suffix if suffix <= 39 else 1900 + suffix

    def _extract_trade_vehicle_km(self, text: str) -> int | None:
        normalized = self._normalize(text)
        km_match = re.search(
            r"\b(\d{1,3}(?:[\.,]\d{3})+|\d{2,6})\s*(mil)?\s*(?:km|quilometragem|quilometros?)\b",
            normalized,
        )
        if not km_match:
            return None
        raw_number = km_match.group(1).replace(".", "").replace(",", "")
        try:
            value = int(raw_number)
        except ValueError:
            return None
        if km_match.group(2):
            value *= 1000
        return value

    def _extract_trade_mechanical_condition(self, text: str) -> str | None:
        normalized = self._normalize(text)
        for label, hints in self.TRADE_MECHANICAL_HINTS.items():
            if any(hint in normalized for hint in hints):
                return label
        return None

    def _extract_trade_body_condition(self, text: str) -> str | None:
        normalized = self._normalize(text)
        for label, hints in self.TRADE_BODY_HINTS.items():
            if any(hint in normalized for hint in hints):
                return label
        return None

    def _extract_trade_documentation_status(self, text: str) -> str | None:
        normalized = self._normalize(text)
        for label, hints in self.TRADE_DOCUMENTATION_HINTS.items():
            if any(hint in normalized for hint in hints):
                return label
        return None
