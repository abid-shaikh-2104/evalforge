# EvalForge frontend

React + TypeScript + Vite single-page app. See the root
[README](../README.md) and [deployment guide](../docs/DEPLOYMENT.md) for the full project.

## Development

```bash
npm install
npm run dev      # http://localhost:5173, proxies /api to http://localhost:8000
npm run lint
npm run build
```

`VITE_API_BASE_URL` sets the API base path (default `/api/v1` via the Vite proxy).
`VITE_PROXY_TARGET` changes the dev proxy target. For a hosted build, set
`VITE_API_BASE_URL` to the deployed API origin at build time, e.g.
`https://evalforge-api.onrender.com/api/v1`.

## Demo mode

When the API reports a seeded demo, the landing page offers **Explore the demo**. The app
stores a short-lived token, shows a sample-data banner, and disables uploads, dataset
editing, and experiment launches. The backend enforces the read-only rule independently.

## Static deployment

`public/_redirects` provides the SPA fallback for Cloudflare Pages and
`public/_headers` adds basic browser hardening headers. Both are copied into `dist/` by
Vite.
