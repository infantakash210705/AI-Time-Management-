import { afterEach } from 'vitest'
import { cleanup } from '@testing-library/react'
class RO { observe() {} unobserve() {} disconnect() {} }
globalThis.ResizeObserver = globalThis.ResizeObserver || RO
window.matchMedia = window.matchMedia || (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} }))
window.HTMLElement.prototype.scrollIntoView = () => {}
afterEach(() => cleanup())
window.__API_BASE__ = process.env.API_BASE || 'http://127.0.0.1:8000/api'
