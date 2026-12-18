import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { Badge, StatCard, EmptyState, PageHeader } from '../components/ui';
import { riskColor, severityBadge, incidentStateBadge, timeAgo, riskDot } from '../lib/format';

describe('UI primitives', () => {
  it('StatCard renders label and value', () => {
    render(<StatCard label="Monitored segments" value={4} sub="pilot corridor" />);
    expect(screen.getByText('Monitored segments')).toBeInTheDocument();
    expect(screen.getByText('4')).toBeInTheDocument();
    expect(screen.getByText('pilot corridor')).toBeInTheDocument();
  });

  it('PageHeader renders title and description', () => {
    render(<PageHeader title="Road Risk Map" description="Geointelligence layer" />);
    expect(screen.getByText('Road Risk Map')).toBeInTheDocument();
    expect(screen.getByText('Geointelligence layer')).toBeInTheDocument();
  });

  it('EmptyState shows hint text', () => {
    render(<EmptyState title="No incidents" hint="Run scenario 5" />);
    expect(screen.getByText('No incidents')).toBeInTheDocument();
    expect(screen.getByText('Run scenario 5')).toBeInTheDocument();
  });

  it('Badge renders children', () => {
    render(<Badge>VERIFIED</Badge>);
    expect(screen.getByText('VERIFIED')).toBeInTheDocument();
  });
});

describe('format helpers', () => {
  it('maps risk categories to classes and dots', () => {
    expect(riskColor('critical')).toContain('red');
    expect(riskColor('low')).toContain('emerald');
    expect(riskDot('high')).toBe('#fb923c');
  });
  it('maps severity and incident states', () => {
    expect(severityBadge('severe')).toContain('red');
    expect(incidentStateBadge('VERIFIED')).toContain('red');
    expect(incidentStateBadge('RESOLVED')).toContain('emerald');
  });
  it('timeAgo handles null and recent timestamps', () => {
    expect(timeAgo(null)).toBe('—');
    expect(timeAgo(new Date().toISOString())).toBe('just now');
  });
});
