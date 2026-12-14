/** Data cards rendered from typed message blocks (weather, exchange_rate, news).
 * Every card shows where the data came from and when it was retrieved. */

export interface CardMeta {
  source: string | null;
  retrieved_at: string | null;
  is_mock: boolean;
}

export interface WeatherBlock extends CardMeta {
  type: "weather";
  location: {
    name: string;
    region: string | null;
    country: string | null;
    timezone: string;
  };
  current: {
    observed_at: string;
    temperature_c: number;
    feels_like_c: number | null;
    humidity_pct: number | null;
    precipitation_mm: number | null;
    wind_kmh: number | null;
    condition: string;
  };
  daily: {
    date: string;
    condition: string;
    max_c: number | null;
    min_c: number | null;
    precipitation_probability_pct: number | null;
  }[];
  other_matches: string[];
}

export interface ExchangeRateBlock extends CardMeta {
  type: "exchange_rate";
  base: string;
  amount: number;
  rate_date: string;
  /** Request order (JSONB does not preserve object key order). */
  quotes?: string[];
  rates: Record<string, number>;
  converted: Record<string, number>;
  note: string;
}

export interface NewsBlock extends CardMeta {
  type: "news";
  query: string | null;
  category: string | null;
  articles: {
    title: string;
    description: string | null;
    url: string;
    source: string | null;
    published_at: string | null;
  }[];
}

export interface RestaurantsBlock extends CardMeta {
  type: "restaurants";
  near: string;
  radius_km: number;
  cuisine: string | null;
  data_source: string;
  note: string;
  restaurants: {
    id: string;
    name: string;
    cuisines: string[];
    address: string | null;
    distance_km: number;
    opening_hours: string | null;
    phone: string | null;
    website: string | null;
    reservation: string | null;
    map_url: string | null;
  }[];
}

export interface WebResultsBlock extends CardMeta {
  type: "web_results";
  query: string;
  data_source: string;
  live_web: boolean;
  note: string;
  results: { title: string; url: string; snippet: string; published: string | null }[];
}

export interface HealthcarePlacesBlock extends CardMeta {
  type: "healthcare_places";
  near: string;
  kind: string;
  specialty: string | null;
  radius_km: number;
  data_source: string;
  note: string;
  places: {
    id: string;
    name: string;
    kind: string;
    specialities: string[];
    matches_specialty: boolean;
    address: string | null;
    distance_km: number;
    opening_hours: string | null;
    phone: string | null;
    website: string | null;
    emergency: boolean | null;
    map_url: string | null;
  }[];
}

export type DataBlock =
  | WeatherBlock
  | ExchangeRateBlock
  | NewsBlock
  | RestaurantsBlock
  | WebResultsBlock
  | HealthcarePlacesBlock;

const CARD_TYPES = new Set(["weather", "exchange_rate", "news", "restaurants", "web_results", "healthcare_places"]);

export function dataBlocks(blocks: Record<string, unknown>[] | null | undefined): DataBlock[] {
  return (blocks ?? []).filter((b) => CARD_TYPES.has(b["type"] as string)) as unknown as DataBlock[];
}

export function DataCards({ blocks }: { blocks: DataBlock[] }) {
  if (!blocks.length) return null;
  return (
    <div className="mb-3 grid gap-2">
      {blocks.map((b, i) => (
        <DataCard key={i} block={b} />
      ))}
    </div>
  );
}

function DataCard({ block }: { block: DataBlock }) {
  switch (block.type) {
    case "weather":
      return <WeatherCard b={block} />;
    case "exchange_rate":
      return <ExchangeRateCard b={block} />;
    case "news":
      return <NewsCard b={block} />;
    case "restaurants":
      return <RestaurantsCard b={block} />;
    case "web_results":
      return <WebResultsCard b={block} />;
    case "healthcare_places":
      return <HealthcareCard b={block} />;
    default:
      return null;
  }
}

function Card({ title, meta, children }: { title: string; meta: CardMeta; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
      {meta.is_mock && (
        <p className="mb-2 rounded bg-amber-50 px-2 py-1 text-xs font-medium text-amber-800">
          Mock data for development — not real
        </p>
      )}
      {children}
      <p className="mt-2 text-[11px] text-slate-400">
        {[meta.source, meta.retrieved_at && `retrieved ${formatDateTime(meta.retrieved_at)}`]
          .filter(Boolean)
          .join(" · ")}
      </p>
    </section>
  );
}

const fmt = (n: number | null | undefined, digits = 0) =>
  n === null || n === undefined ? "–" : n.toLocaleString(undefined, { maximumFractionDigits: digits });

function formatDateTime(iso: string) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** Open-Meteo local times have no offset ("2026-12-11T14:00"); show them as written. */
function localClock(iso: string) {
  const m = /T(\d{2}):(\d{2})/.exec(iso);
  return m ? `${m[1]}:${m[2]}` : iso;
}

function weekday(date: string, index: number) {
  if (index === 0) return "Today";
  const d = new Date(`${date}T12:00:00`);
  return Number.isNaN(d.getTime()) ? date : d.toLocaleDateString(undefined, { weekday: "short" });
}

function WeatherCard({ b }: { b: WeatherBlock }) {
  const place = [b.location.name, b.location.region !== b.location.name ? b.location.region : null, b.location.country]
    .filter(Boolean)
    .join(", ");
  const c = b.current;
  return (
    <Card title={`Weather in ${place}`} meta={b}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-slate-700">{place}</p>
          <p className="text-xs text-slate-500">
            {c.condition} · observed {localClock(c.observed_at)} local time
          </p>
        </div>
        <p className="text-3xl font-semibold tabular-nums text-slate-900">{fmt(c.temperature_c, 1)}°C</p>
      </div>
      <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
        <div><dt className="inline">Feels like </dt><dd className="inline">{fmt(c.feels_like_c, 1)}°C</dd></div>
        <div><dt className="inline">Humidity </dt><dd className="inline">{fmt(c.humidity_pct)}%</dd></div>
        <div><dt className="inline">Wind </dt><dd className="inline">{fmt(c.wind_kmh)} km/h</dd></div>
        <div><dt className="inline">Precipitation </dt><dd className="inline">{fmt(c.precipitation_mm, 1)} mm</dd></div>
      </dl>
      {b.daily.length > 0 && (
        <ol className="mt-3 grid grid-cols-[repeat(auto-fit,minmax(5.5rem,1fr))] gap-1.5">
          {b.daily.map((d, i) => (
            <li key={d.date} className="rounded-lg bg-slate-50 px-2 py-1.5 text-xs">
              <p className="font-medium text-slate-700">{weekday(d.date, i)}</p>
              <p className="truncate text-slate-500" title={d.condition}>{d.condition}</p>
              <p className="tabular-nums text-slate-700">
                {fmt(d.max_c)}° / <span className="text-slate-400">{fmt(d.min_c)}°</span>
              </p>
              {d.precipitation_probability_pct !== null && (
                <p className="text-slate-500">Rain {fmt(d.precipitation_probability_pct)}%</p>
              )}
            </li>
          ))}
        </ol>
      )}
      {b.other_matches.length > 0 && (
        <p className="mt-2 text-xs text-slate-500">Other places with this name: {b.other_matches.join("; ")}</p>
      )}
    </Card>
  );
}

function ExchangeRateCard({ b }: { b: ExchangeRateBlock }) {
  const quotes = (b.quotes ?? Object.keys(b.converted)).filter((q) => q in b.converted);
  return (
    <Card title={`Exchange rates from ${b.base}`} meta={b}>
      <ul className="space-y-1">
        {quotes.map((q) => (
          <li key={q} className="flex flex-wrap items-baseline justify-between gap-2">
            <span className="text-lg font-semibold tabular-nums text-slate-900">
              {fmt(b.amount, 2)} {b.base} = {fmt(b.converted[q], 2)} {q}
            </span>
            <span className="text-xs tabular-nums text-slate-500">
              1 {b.base} = {fmt(b.rates[q], 4)} {q}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-slate-500">
        Rates dated {b.rate_date}. {b.note}
      </p>
    </Card>
  );
}

function safeUrl(url: string) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch {
    return null;
  }
}

function NewsCard({ b }: { b: NewsBlock }) {
  const heading = b.query ? `News: ${b.query}` : `Top headlines${b.category && b.category !== "general" ? `: ${b.category}` : ""}`;
  return (
    <Card title={heading} meta={b}>
      <p className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">{heading}</p>
      <ul className="divide-y divide-slate-100">
        {b.articles.map((a) => {
          const href = safeUrl(a.url);
          return (
            <li key={a.url} className="py-2">
              {href ? (
                <a href={href} target="_blank" rel="noopener noreferrer nofollow ugc" className="text-sm font-medium text-blue-700 hover:underline">
                  {a.title}
                </a>
              ) : (
                <span className="text-sm font-medium">{a.title}</span>
              )}
              <p className="text-xs text-slate-500">
                {[a.source, a.published_at && formatDateTime(a.published_at)].filter(Boolean).join(" · ")}
              </p>
              {a.description && <p className="mt-0.5 line-clamp-2 text-xs text-slate-600">{a.description}</p>}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

function telHref(phone: string) {
  const digits = phone.replace(/[^\d+]/g, "");
  return digits.length >= 6 ? `tel:${digits}` : null;
}

function RestaurantsCard({ b }: { b: RestaurantsBlock }) {
  const title = `Restaurants near ${b.near}`;
  return (
    <Card title={title} meta={{ ...b, source: b.data_source }}>
      <p className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">
        {b.cuisine ? `${b.cuisine} · ` : ""}within {fmt(b.radius_km, 1)} km of {b.near}
      </p>
      {b.restaurants.length === 0 ? (
        <p className="text-sm text-slate-600">No listed restaurants found here. Try a wider area or another cuisine.</p>
      ) : (
        <ul className="divide-y divide-slate-100">
          {b.restaurants.map((r) => {
            const site = r.website ? safeUrl(r.website) : null;
            const map = r.map_url ? safeUrl(r.map_url) : null;
            const tel = r.phone ? telHref(r.phone) : null;
            return (
              <li key={r.id} className="py-2 text-sm">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <span className="font-medium text-slate-900">{r.name}</span>
                  <span className="text-xs tabular-nums text-slate-500">{fmt(r.distance_km, 1)} km</span>
                </div>
                {(r.cuisines.length > 0 || r.address) && (
                  <p className="text-xs text-slate-500">
                    {[r.cuisines.join(", "), r.address].filter(Boolean).join(" · ")}
                  </p>
                )}
                {r.opening_hours && <p className="text-xs text-slate-600">Hours: {r.opening_hours}</p>}
                <p className="mt-0.5 flex flex-wrap gap-x-3 text-xs">
                  {r.phone &&
                    (tel ? (
                      <a className="text-blue-700 hover:underline" href={tel}>{r.phone}</a>
                    ) : (
                      <span>{r.phone}</span>
                    ))}
                  {site && (
                    <a className="text-blue-700 hover:underline" href={site} target="_blank" rel="noopener noreferrer nofollow">
                      Website
                    </a>
                  )}
                  {map && (
                    <a className="text-blue-700 hover:underline" href={map} target="_blank" rel="noopener noreferrer">
                      Map
                    </a>
                  )}
                  {r.reservation && <span className="text-slate-500">Reservations: {r.reservation}</span>}
                </p>
              </li>
            );
          })}
        </ul>
      )}
      <p className="mt-2 text-xs text-slate-500">{b.note}</p>
    </Card>
  );
}

function WebResultsCard({ b }: { b: WebResultsBlock }) {
  return (
    <Card title={b.live_web ? "Web results" : "Encyclopedia results"} meta={{ ...b, source: b.data_source }}>
      <ul className="space-y-2">
        {b.results.map((r) => {
          const href = safeUrl(r.url);
          return (
            <li key={r.url} className="text-sm">
              {href ? (
                <a className="font-medium text-blue-700 hover:underline" href={href} target="_blank" rel="noopener noreferrer nofollow ugc">
                  {r.title}
                </a>
              ) : (
                <span className="font-medium">{r.title}</span>
              )}
              {r.snippet && <p className="text-xs text-slate-600">{r.snippet}</p>}
            </li>
          );
        })}
      </ul>
      <p className="mt-2 text-xs text-slate-500">{b.note}</p>
    </Card>
  );
}

const KIND_LABEL: Record<string, string> = {
  hospital: "Hospital",
  clinic: "Clinic",
  doctors: "Doctor",
  dentist: "Dentist",
  pharmacy: "Pharmacy",
};

function HealthcareCard({ b }: { b: HealthcarePlacesBlock }) {
  const what = b.specialty ? `${b.specialty} care` : "Healthcare";
  return (
    <Card title={`${what} near ${b.near}`} meta={{ ...b, source: b.data_source }}>
      {b.places.length === 0 ? (
        <p className="text-sm text-slate-600">No listed places found here. Try a wider area.</p>
      ) : (
        <ul className="divide-y divide-slate-100">
          {b.places.map((p) => {
            const site = p.website ? safeUrl(p.website) : null;
            const map = p.map_url ? safeUrl(p.map_url) : null;
            const tel = p.phone ? telHref(p.phone) : null;
            return (
              <li key={p.id} className="py-2 text-sm">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <span className="font-medium text-slate-900">
                    {p.name}
                    {p.matches_specialty && (
                      <span className="ml-2 rounded bg-emerald-50 px-1.5 py-0.5 text-xs font-normal text-emerald-700">
                        {b.specialty}
                      </span>
                    )}
                  </span>
                  <span className="text-xs tabular-nums text-slate-500">{fmt(p.distance_km, 1)} km</span>
                </div>
                <p className="text-xs text-slate-500">
                  {[KIND_LABEL[p.kind] ?? p.kind, p.emergency ? "Emergency department" : null, p.specialities.join(", "), p.address]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
                {p.opening_hours && <p className="text-xs text-slate-600">Hours: {p.opening_hours}</p>}
                <p className="mt-0.5 flex flex-wrap gap-x-3 text-xs">
                  {p.phone &&
                    (tel ? (
                      <a className="text-blue-700 hover:underline" href={tel}>{p.phone}</a>
                    ) : (
                      <span>{p.phone}</span>
                    ))}
                  {site && (
                    <a className="text-blue-700 hover:underline" href={site} target="_blank" rel="noopener noreferrer nofollow">
                      Website
                    </a>
                  )}
                  {map && (
                    <a className="text-blue-700 hover:underline" href={map} target="_blank" rel="noopener noreferrer">
                      Map
                    </a>
                  )}
                </p>
              </li>
            );
          })}
        </ul>
      )}
      <p className="mt-2 text-xs text-slate-500">{b.note}</p>
    </Card>
  );
}
