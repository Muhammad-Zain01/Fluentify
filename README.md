<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/fluentify-logo-dark.svg">
    <img src="brand/fluentify-logo.svg" alt="Fluentify" width="360">
  </picture>
</p>

# Fluentify

Practise speaking English through voice conversations with Mira, an AI tutor.

After starting the app, open **Settings → API keys** and add an OpenRouter,
OpenAI or Anthropic key. Models and speech providers are chosen in Settings too;
see [AI providers and API keys](backend/README.md#ai-providers-and-api-keys).

Start the frontend, backend, and local speech service from the project root:

```sh
./start.sh
```

The launcher runs `backend/start_backend.sh`, and `npm run dev` in `frontend/`.
Frontend and backend logs share the terminal. Press **Ctrl+C** to stop both;
if either exits, the launcher stops the other. An existing speech service reused
by the backend stays running.

Before the first run, install Node.js, install frontend dependencies with
`npm ci` from `frontend/`, and complete the
[backend setup](backend/README.md), including PostgreSQL, the database
migration and, if you want local speech, its models. The launcher does not
install dependencies or apply migrations.

The frontend normally runs at <http://localhost:5173> and the backend at
<http://localhost:8000>. Backend launcher arguments are forwarded, for example
`./start.sh --no-reload`. When changing its port with `--port`, also update
`frontend/.env.local` as described in the [frontend guide](frontend/README.md).

For backend-only work, run `./backend/start_backend.sh`. Use an absolute path
to either launcher to run it from another directory.
