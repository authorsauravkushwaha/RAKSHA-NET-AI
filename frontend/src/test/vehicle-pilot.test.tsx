import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import VehiclePilot from '../pages/authority/VehiclePilot';

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const renderPilot = () => render(<MemoryRouter><VehiclePilot /></MemoryRouter>);
afterEach(() => vi.unstubAllGlobals());

it('shows measured service status and only vehicle registrations, with source labels', async () => {
  vi.stubGlobal('fetch', vi.fn(async (path: string) => path.endsWith('/health')
    ? json({ status: 'ok', database: { ok: true }, timestamp: '2026-01-01T00:00:00Z' })
    : json({ sensors: [
      { id: '1', code: 'DEMO-CAR', sensor_type: 'vehicle', is_simulated: true },
      { id: '2', code: 'FIELD-UNIT', sensor_type: 'vehicle', is_simulated: false },
      { id: '3', code: 'ROAD-CAMERA', sensor_type: 'camera', is_simulated: true },
    ] })));
  renderPilot();
  expect(await screen.findByText('Reachable')).toBeInTheDocument();
  expect(await screen.findByText('DEMO-CAR')).toBeInTheDocument();
  expect(screen.getByText('FIELD-UNIT')).toBeInTheDocument();
  expect(screen.getByText('Simulated')).toBeInTheDocument();
  expect(screen.getByText('Non-simulated')).toBeInTheDocument();
  expect(screen.queryByText('ROAD-CAMERA')).not.toBeInTheDocument();
});

it('distinguishes a degraded database and failed registry from an empty fleet', async () => {
  vi.stubGlobal('fetch', vi.fn(async (path: string) => path.endsWith('/health')
    ? json({ status: 'degraded', database: { ok: false }, timestamp: '2026-01-01T00:00:00Z' })
    : json({ detail: 'Registry unavailable' }, 503)));
  renderPilot();
  expect(await screen.findByText('Degraded')).toBeInTheDocument();
  expect(await screen.findByRole('alert')).toHaveTextContent('Registry unavailable');
  expect(screen.queryByText('No vehicle units registered')).not.toBeInTheDocument();
});
