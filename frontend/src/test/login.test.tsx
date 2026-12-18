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
          <Route path="/authority/overview" element={<p>overview-page</p>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe('Login page', () => {
  beforeEach(() => { mockFetch.mockReset(); localStorage.clear(); });

  it('renders the demo accounts and disclaimer', async () => {
    renderLogin();
    expect((await screen.findAllByText(/RAKSHA-NET/i)).length).toBeGreaterThan(0);
    expect(screen.getByText(/never contacts real emergency services/i)).toBeInTheDocument();
    expect(screen.getByText('authority@raksha-net.demo')).toBeInTheDocument();
  });

  it('validates required fields (native required attributes)', async () => {
    renderLogin();
    const button = await screen.findByRole('button', { name: /enter control centre/i });
    expect(button).toBeEnabled();
    expect(screen.getByLabelText(/email/i)).toBeRequired();
    expect(screen.getByLabelText(/password/i)).toBeRequired();
  });

  it('navigates on successful login', async () => {
    mockFetch.mockResolvedValueOnce(new Response(JSON.stringify({
      access_token: 'tok', refresh_token: 'ref',
      user: { id: 'u1', email: 'authority@raksha-net.demo', full_name: 'Test', role: 'AUTHORITY', phone: '', is_active: true, created_at: '', last_login: null },
    }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    renderLogin();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /enter control centre/i }));
    await waitFor(() => expect(screen.getByText('overview-page')).toBeInTheDocument());
  });

  it('shows API error message on bad credentials', async () => {
    mockFetch.mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'Invalid email or password' }), { status: 401, headers: { 'Content-Type': 'application/json' } }));
    renderLogin();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /enter control centre/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password');
  });
});
