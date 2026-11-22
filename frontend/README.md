# Frontend

The browser interface uses Next.js, React, TypeScript, and Tailwind CSS.
See the [project README](../README.md) for full setup and the
[Stage 1 guide](../docs/STAGE_1.md) for explanations and exercises.

- `npm.cmd run dev`: start locally at http://127.0.0.1:3000.
- `npm.cmd run typecheck`: verify TypeScript types.
- `npm.cmd run build`: verify the production build.
- `npm.cmd run lint`: run the generated ESLint configuration when needed.

`src/app/page.tsx` is the home page. `src/app/layout.tsx` supplies the shared
HTML layout. The interactive health check lives in
`src/components/connection-check.tsx`.

Copy `.env.example` to `.env.local` for local settings. Values prefixed with
`NEXT_PUBLIC_` are visible in the browser and must never contain secrets.
