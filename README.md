# English learning app

Start the frontend, backend, and local speech service from the project root:

```sh
./start.sh
```

The launcher runs `backend/start_backend.sh` and `yarn dev` from `frontend/`.
Frontend and backend logs share the terminal. Press **Ctrl+C** to stop both;
if either exits, the launcher stops the other. An existing speech service reused
by the backend stays running.

Before the first run, install Yarn, install frontend dependencies with
`npm ci` from `frontend/`, and complete the
[backend setup](backend/README.md), including PostgreSQL, migrations, and local
speech setup. The launcher does not install dependencies or apply migrations.

The frontend normally runs at <http://localhost:5173> and the backend at
<http://localhost:8000>. Backend launcher arguments are forwarded, for example
`./start.sh --no-reload`. When changing its port with `--port`, also update
`frontend/.env.local` as described in the [frontend guide](frontend/README.md).

For backend-only work, `./start_backend.sh` and `./backend/start_backend.sh`
remain available. Use an absolute path to any launcher to run it from another
directory.
