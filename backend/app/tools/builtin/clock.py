"""Real tool: current date/time anywhere. Computed locally from the IANA tz database."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field

from app.tools.base import Tool, ToolContext, ToolError


class CurrentTimeInput(BaseModel):
    timezone: str = Field(
        description=(
            "IANA timezone name, e.g. 'Asia/Kolkata', 'America/New_York', 'Europe/London'. "
            "Map a city or country to its timezone yourself; for countries with several "
            "timezones, call once per timezone you need."
        ),
        min_length=1,
        max_length=64,
    )


class CurrentTimeOutput(BaseModel):
    timezone: str
    local_datetime: str = Field(description="ISO 8601 with UTC offset")
    weekday: str
    utc_offset: str
    abbreviation: str


class CurrentTimeTool(Tool[CurrentTimeInput, CurrentTimeOutput]):
    name = "get_current_time"
    description = "Get the current local date and time in a given IANA timezone."
    domain = "general"
    input_model = CurrentTimeInput
    output_model = CurrentTimeOutput
    activity_label = "Checking the current time"
    source = "System clock + IANA time zone database"
    timeout_seconds = 2.0

    async def run(self, args: CurrentTimeInput, ctx: ToolContext) -> CurrentTimeOutput:
        try:
            tz = ZoneInfo(args.timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ToolError("unknown_timezone", f"Unknown timezone {args.timezone!r}.") from exc
        local = ctx.now.astimezone(tz)
        offset = local.strftime("%z")
        return CurrentTimeOutput(
            timezone=args.timezone,
            local_datetime=local.isoformat(timespec="seconds"),
            weekday=local.strftime("%A"),
            utc_offset=f"{offset[:3]}:{offset[3:]}",
            abbreviation=local.tzname() or "",
        )
