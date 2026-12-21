import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '../contexts/AuthContext';
import Login from '../pages/Login';

const mockFetch = vi.fn();
globalThis.fetch = mockFetch as unknown as typeof fetch;

function renderLogin() {
  return render(
    <MemoryRouter initialEntries={['/login']}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/authority/vehicle-pilot" element={<p>vehicle-pilot-page</p>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe('Login page', () => {
  beforeEach(() => { mockFetch.mockReset(); localStorage.clear(); });

  it('defaults to driver SMS without displaying demo credentials', async () => {
    renderLogin();
    expect((await screen.findAllByText(/RAKSHA-NET/i)).length).toBeGreaterThan(0);
    expect(screen.getByText(/never contacts real emergency services/i)).toBeInTheDocument();
    expect(screen.getByLabelText('Mobile number')).toHaveValue('');
    expect(screen.queryByText('authority@raksha-net.demo')).not.toBeInTheDocument();
  });

  it('validates required fields (native required attributes)', async () => {
    renderLogin();
    await userEvent.click(screen.getByRole('tab', { name: 'Staff password' }));
    const button = await screen.findByRole('button', { name: /enter control centre/i });
    expect(button).toBeEnabled();
    expect(screen.getByLabelText(/email/i)).toBeRequired();
    expect(screen.getByLabelText(/password/i)).toBeRequired();
  });

  it('navigates on successful login', async () => {
    mockFetch.mockImplementation(async (url: string) => {
      // session restore probe (access token is memory-only) then the login call
      if (String(url).endsWith('/auth/me')) {
        return new Response(JSON.stringify({ detail: 'Not authenticated' }),
          { status: 401, headers: { 'Content-Type': 'application/json' } });
      }
      return new Response(JSON.stringify({
        access_token: 'tok', refresh_token_set: true,
        user: { id: 'u1', email: 'authority@raksha-net.demo', full_name: 'Test', role: 'AUTHORITY', phone: '', is_active: true, created_at: '', last_login: null },
      }), { status: 200, headers: { 'Content-Type': 'application/json' } });
    });
    renderLogin();
    const user = userEvent.setup();
    await user.click(screen.getByRole('tab', { name: 'Staff password' }));
    await user.type(screen.getByLabelText(/^email$/i), 'staff@example.org');
    await user.type(screen.getByLabelText(/^password$/i), 'test-password');
    await user.click(await screen.findByRole('button', { name: /enter control centre/i }));
    await waitFor(() => expect(screen.getByText('vehicle-pilot-page')).toBeInTheDocument());
  });

  it('shows API error message on bad credentials', async () => {
    mockFetch.mockImplementation(async (url: string) => {
      const detail = String(url).endsWith('/auth/me') ? 'Not authenticated' : 'Invalid email or password';
      return new Response(JSON.stringify({ detail }),
        { status: 401, headers: { 'Content-Type': 'application/json' } });
    });
    renderLogin();
    const user = userEvent.setup();
    await user.click(screen.getByRole('tab', { name: 'Staff password' }));
    await user.type(screen.getByLabelText(/^email$/i), 'staff@example.org');
    await user.type(screen.getByLabelText(/^password$/i), 'test-password');
    await user.click(await screen.findByRole('button', { name: /enter control centre/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password');
  });
});
