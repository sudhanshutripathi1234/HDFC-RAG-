// Same-origin default when UI is served by FastAPI (local / Railway).
// Vercel deploy overwrites web/config.js via scripts/write-web-config.js.
window.__API_BASE__ = window.__API_BASE__ || "";
