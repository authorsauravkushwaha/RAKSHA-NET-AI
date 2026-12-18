/**
 * Live weather for the monitoring corridor — Open-Meteo (https://open-meteo.com).
 * Free, no API key, CORS-enabled, CC-BY attribution required (shown in UI).
 * This is REAL weather for the given coordinates — NOT corridor sensor calibration.
 * On any failure the caller must render an explicit offline state; never fake values.
 */

export interface LiveWeather {
  temperature_2m: number;
  relative_humidity_2m: number;
  precipitation: number;      // mm (current)
  rain: number;               // mm (current)
  wind_speed_10m: number;     // km/h
  weather_code: number;
  observed_at: string;        // ISO timestamp from provider
  source: 'open-meteo';
}

// Demo corridor reference point — NH-16 Kharagpur bypass curve (simulation geography).
export const CORRIDOR = { lat: 22.3355, lng: 87.3235, label: 'NH-16 curve · Kharagpur (demo corridor)' };

const WMO: Record<number, string> = {
  0: 'Clear sky', 1: 'Mainly clear', 2: 'Partly cloudy', 3: 'Overcast',
  45: 'Fog', 48: 'Depositing rime fog',
  51: 'Light drizzle', 53: 'Moderate drizzle', 55: 'Dense drizzle',
  56: 'Freezing drizzle', 57: 'Freezing drizzle',
  61: 'Slight rain', 63: 'Moderate rain', 65: 'Heavy rain',
  66: 'Freezing rain', 67: 'Freezing rain',
  71: 'Slight snow', 73: 'Moderate snow', 75: 'Heavy snow', 77: 'Snow grains',
  80: 'Slight rain showers', 81: 'Moderate rain showers', 82: 'Violent rain showers',
  85: 'Slight snow showers', 86: 'Heavy snow showers',
  95: 'Thunderstorm', 96: 'Thunderstorm w/ hail', 99: 'Thunderstorm w/ hail',
};

export const describeWeatherCode = (code: number) => WMO[code] ?? `WMO ${code}`;

export async function fetchLiveWeather(lat = CORRIDOR.lat, lng = CORRIDOR.lng): Promise<LiveWeather> {
  const url = `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lng}`
    + '&current=temperature_2m,relative_humidity_2m,precipitation,rain,wind_speed_10m,weather_code&timezone=auto';
  const res = await fetch(url, { signal: AbortSignal.timeout(6000) });
  if (!res.ok) throw new Error(`Open-Meteo HTTP ${res.status}`);
  const body = await res.json();
  const cur = body?.current;
  if (!cur) throw new Error('Open-Meteo: unexpected payload shape');
  return { ...cur, observed_at: cur.time, source: 'open-meteo' } as LiveWeather;
}
