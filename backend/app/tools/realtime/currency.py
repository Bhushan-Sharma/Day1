"""Real tool: currency exchange rates. Provider: Frankfurter (no API key).

Frankfurter serves the European Central Bank's reference rates, published once per working
day (around 16:00 CET). They are not live market quotes; the tool says so in its output."""

import re
from datetime import date as Date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.tools.base import Tool, ToolContext, ToolError
from app.tools.http import ProviderAdapter

_CODE = re.compile(r"^[A-Z]{3}$")


def _code(value: str) -> str:
    code = value.strip().upper()
    if not _CODE.match(code):
        raise ValueError(f"{value!r} is not a 3-letter ISO 4217 currency code")
    return code


class ExchangeRateInput(BaseModel):
    base: str = Field(description="ISO 4217 code to convert from, e.g. 'USD'.")
    quotes: list[str] = Field(
        description="ISO 4217 codes to convert to, e.g. ['INR', 'EUR'].",
        min_length=1,
        max_length=10,
    )
    amount: float = Field(default=1, gt=0, le=1e12, description="Amount in the base currency.")
    date: Date | None = Field(
        default=None,
        description="Historical date (YYYY-MM-DD). Omit for the latest available rates.",
    )

    @field_validator("base")
    @classmethod
    def _base(cls, v: str) -> str:
        return _code(v)

    @field_validator("quotes")
    @classmethod
    def _quotes(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(_code(q) for q in v))


class ExchangeRateOutput(BaseModel):
    base: str
    amount: float
    rate_date: str = Field(description="Date the reference rates were published")
    quotes: list[str] = Field(description="Quote currencies in the order requested")
    rates: dict[str, float] = Field(description="Units of each quote currency per 1 base unit")
    converted: dict[str, float] = Field(description="`amount` converted to each quote")
    note: str


NOTE = (
    "European Central Bank reference rates, published once per working day around 16:00 "
    "CET. Not live market rates; banks and card providers add their own margin."
)


class Frankfurter(ProviderAdapter):
    name = "Frankfurter"
    base_url = "https://api.frankfurter.dev/v1"

    async def rates(self, base: str, quotes: list[str], on: Date | None) -> dict[str, Any]:
        path = f"/{on.isoformat()}" if on else "/latest"
        try:
            data = await self.get_json(path, params={"base": base, "symbols": ",".join(quotes)})
        except ToolError as exc:
            if exc.code == "provider_rejected":
                raise ToolError(
                    "unsupported_currency",
                    "One of these currencies is not covered by the ECB reference rates "
                    "(about 30 major currencies, e.g. USD, EUR, GBP, INR, JPY, AUD, CAD).",
                ) from exc
            raise
        if not isinstance(data, dict) or not isinstance(data.get("rates"), dict):
            raise ToolError("invalid_provider_response", "Frankfurter returned unexpected data.")
        return data


class ExchangeRateTool(Tool[ExchangeRateInput, ExchangeRateOutput]):
    name = "get_exchange_rate"
    description = (
        "Convert an amount between currencies using European Central Bank daily reference "
        "rates (Frankfurter). Always state the rate date and that these are reference rates, "
        "not live market rates."
    )
    domain = "realtime_info"
    input_model = ExchangeRateInput
    output_model = ExchangeRateOutput
    activity_label = "Checking exchange rates"
    source = "European Central Bank via Frankfurter"
    cache_ttl_seconds = 3600

    def __init__(self, provider: Frankfurter | None = None):
        self._provider = provider

    @property
    def provider(self) -> Frankfurter:
        if self._provider is None:
            self._provider = Frankfurter()
        return self._provider

    async def run(self, args: ExchangeRateInput, ctx: ToolContext) -> ExchangeRateOutput:
        if args.date and args.date > ctx.now.date():
            raise ToolError("invalid_date", "Exchange rates are not available for future dates.")
        others = [q for q in args.quotes if q != args.base]
        rates: dict[str, float] = {}
        rate_date = (args.date or ctx.now.date()).isoformat()
        if others:
            data = await self.provider.rates(args.base, others, args.date)
            rate_date = str(data.get("date") or rate_date)
            for q in others:
                if q not in data["rates"]:
                    raise ToolError("unsupported_currency", f"No reference rate for {q}.")
                rates[q] = float(data["rates"][q])
        if args.base in args.quotes:
            rates[args.base] = 1.0
        amount = Decimal(str(args.amount))
        converted = {
            q: float((amount * Decimal(str(r))).quantize(Decimal("0.0001")))
            for q, r in rates.items()
        }
        return ExchangeRateOutput(
            base=args.base,
            amount=args.amount,
            rate_date=rate_date,
            quotes=[q for q in args.quotes if q in rates],
            rates={q: rates[q] for q in args.quotes if q in rates},
            converted={q: converted[q] for q in args.quotes if q in converted},
            note=NOTE,
        )

    def ui_block(self, data: dict[str, Any]) -> dict[str, Any] | None:
        return {"type": "exchange_rate", **data}
