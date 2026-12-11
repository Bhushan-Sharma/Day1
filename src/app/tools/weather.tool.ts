import { HttpClient } from '@angular/common/http';
import { firstValueFrom, timeout } from 'rxjs';
import { AgentTool, input } from './agent-tool';

interface Place {
  name: string;
  admin1?: string;
  admin2?: string;
  latitude: number;
  longitude: number;
}

interface CurrentWeather {
  time: string;
  temperature_2m: number;
  relative_humidity_2m: number;
  weather_code: number;
}

const conditions: Record<number, string> = {
  0: 'Clear sky', 1: 'Mainly clear', 2: 'Partly cloudy', 3: 'Overcast',
  45: 'Fog', 48: 'Depositing rime fog',
  51: 'Light drizzle', 53: 'Moderate drizzle', 55: 'Dense drizzle',
  56: 'Light freezing drizzle', 57: 'Dense freezing drizzle',
  61: 'Slight rain', 63: 'Moderate rain', 65: 'Heavy rain',
  66: 'Light freezing rain', 67: 'Heavy freezing rain',
  71: 'Slight snowfall', 73: 'Moderate snowfall', 75: 'Heavy snowfall', 77: 'Snow grains',
  80: 'Slight rain showers', 81: 'Moderate rain showers', 82: 'Violent rain showers',
  85: 'Slight snow showers', 86: 'Heavy snow showers',
  95: 'Thunderstorm', 96: 'Thunderstorm with slight hail', 99: 'Thunderstorm with heavy hail',
};

export function weatherTool(http: HttpClient): AgentTool {
  return {
    description: 'Get current point weather for a city, district, or state in India using Open-Meteo.',
    properties: { cityOrRegion: { type: 'string', description: 'Indian place name, e.g. Nagpur' } },
    required: ['cityOrRegion'],
    status: (args) => `Checking weather in ${input(args, 'cityOrRegion')}…`,
    async execute(args) {
      const name = input(args, 'cityOrRegion');
      const location = await firstValueFrom(http.get<{ results?: Place[] }>(
        'https://geocoding-api.open-meteo.com/v1/search',
        { params: { name, count: 1, countryCode: 'IN' } },
      ).pipe(timeout(12000)));
      const place = location.results?.[0];
      if (!place) return { error: `No Indian match for "${name}". Ask for a nearby city or another spelling.` };

      const { current } = await firstValueFrom(http.get<{ current?: CurrentWeather }>(
        'https://api.open-meteo.com/v1/forecast',
        { params: {
          latitude: place.latitude,
          longitude: place.longitude,
          current: 'temperature_2m,relative_humidity_2m,weather_code',
          temperature_unit: 'celsius',
          timezone: 'Asia/Kolkata',
        } },
      ).pipe(timeout(12000)));
      if (!current || !Number.isFinite(current.temperature_2m) ||
          !Number.isFinite(current.relative_humidity_2m)) {
        return { error: 'Current weather data is unavailable for this location.' };
      }
      return {
        location: [...new Set([place.name, place.admin2, place.admin1, 'India'].filter(Boolean))].join(', '),
        temperatureC: current.temperature_2m,
        humidityPercent: current.relative_humidity_2m,
        condition: conditions[current.weather_code] ?? `Weather code ${current.weather_code}`,
        localTime: current.time,
        timezone: 'Asia/Kolkata',
      };
    },
  };
}
