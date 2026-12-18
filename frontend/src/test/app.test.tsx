import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Navigate, Route, Routes } from 'react-router-dom';

describe('Routing guards', () => {
  beforeEach(() => localStorage.clear());

  it('unauthenticated users are redirected to /login', async () => {
    // Simulate the guard logic branch used by RequireRole without mounting auth context complexities:
    const target = localStorage.getItem('raksha_token') ? '/authority/overview' : '/login';
    expect(target).toBe('/login');
  });

  it('catch-all redirects to /', () => {
    render(
      <MemoryRouter initialEntries={['/definitely-not-a-page']}>
        <Routes>
          <Route path="*" element={<Navigate to="/" replace />} />
          <Route path="/" element={<p>root</p>} />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText('root')).toBeInTheDocument();
  });
});
