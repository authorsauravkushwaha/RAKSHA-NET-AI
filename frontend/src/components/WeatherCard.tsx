import { useEffect, useState } from 'react';
import { CORRIDOR, describeWeatherCode, fetchLiveWeather, type LiveWeather } from '../lib/weather';

/** Live Open-Meteo weather for the demo corridor. Real provider data — never fabricated; explicit offline state on failure. */
export default function WeatherCard() {
  const [wx, setWx] = useState<LiveWeather | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    fetchLiveWeather()
      .then((w) => { if (alive) setWx(w); })
      .catch((e) => { if (alive) setError(e instanceof Error ? e.message : 'fetch failed'); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, []);

  return (
    <div className="flex h-full flex-col rounded-xl border border-edge bg-panel p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] uppercase tracking-widest text-inkdim">Live corridor weather</p>
        <span className="text-[8px] uppercase tracking-widest text-inkdim/70">Open-Meteo · real data</span>
      </div>
      {loading && <p className="mt-3 animate-pulse-soft text-xs text-inkdim">Contacting api.open-meteo.com…</p>}
      {error && (
        <div className="mt-3 rounded-lg border border-amber-400/30 bg-amber-400/5 p-2 text-[11px] leading-snug text-amber-200">
          Live weather unreachable ({error}). Showing no values rather than invented ones.
        </div>
      )}
      {wx && (
        <div className="mt-3 flex flex-1 flex-col">
          <div className="flex items-end gap-4">
            <p className="text-4xl font-semibold tabular-nums text-emerald-300">{Math.round(wx.temperature_2m)}°<span className="text-lg text-inkdim">C</span></p>
            <div className="pb-1 text-[11px] leading-tight text-inkdim">
              <p className="font-semibold text-ink">{describeWeatherCode(wx.weather_code)}</p>
              <p>Humidity {wx.relative_humidity_2m}% · Wind {Math.round(wx.wind_speed_10m)} km/h</p>
              <p>Precip {wx.precipitation} mm{wx.rain > 0 ? ` (rain ${wx.rain} mm)` : ''}</p>
            </div>
          </div>
          <div className="mt-auto flex items-center justify-between gap-2 pt-3 text-[9px] text-inkdim">
            <span>{CORRIDOR.label} · {wx.observed_at?.replace('T', ' ')} local</span>
            <a className="underline underline-offset-2 hover:text-ink" href="https://open-meteo.com/" target="_blank" rel="noreferrer">© Open-Meteo (CC BY)</a>
          </div>
        </div>
      )}
    </div>
  );
}
