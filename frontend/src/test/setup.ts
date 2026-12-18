import '@testing-library/jest-dom/vitest';
import { vi } from 'vitest';

// jsdom lacks these browser APIs used by the app
if (!window.matchMedia) {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: false, media: query, onchange: null,
    addListener: vi.fn(), removeListener: vi.fn(),
    addEventListener: vi.fn(), removeEventListener: vi.fn(), dispatchEvent: vi.fn(),
  }));
}
class ResizeObserverStub { observe() {} unobserve() {} disconnect() {} }
(window as unknown as { ResizeObserver: typeof ResizeObserverStub }).ResizeObserver = ResizeObserverStub;
if (!window.WebSocket) {
  (window as unknown as { WebSocket: unknown }).WebSocket = class {
    onopen: unknown = null; onclose: unknown = null; onmessage: unknown = null; onerror: unknown = null;
    constructor() { setTimeout(() => (this.onclose as null | (() => void))?.call(null), 0); }
    close() {}
  };
}
