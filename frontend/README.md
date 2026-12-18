# DevBlogs front end

A React (Vite) reading experience for the DevBlogs Django API.

```bash
npm install
cp .env.example .env.local     # set VITE_API_URL etc.
npm run dev                    # http://localhost:5173
npm test
npm run build
```

The Django server must be running and must list this app's origin in
`FRONTEND_URL` (see `config/settings.py`). Full walkthrough:
[`docs/13-react-frontend.md`](../docs/13-react-frontend.md).

Every `VITE_*` variable is bundled into public JavaScript. Never put secrets in them.
