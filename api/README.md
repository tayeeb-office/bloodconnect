# API

Start with `python run_web.py`, then open http://127.0.0.1:8000/docs. Log in there with `POST /api/auth/login` first.

| Step | Who |
|---|---|
| `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/me` | everyone |
| `POST /api/requests` | hospital |
| `GET /api/requests`, `GET /api/requests/{id}`, `POST /api/requests/{id}/match` | hospital (own requests), admin (all) |
| `POST /api/volunteers` | everyone, the volunteer waits for approval |
| `GET /api/volunteers/pending`, `POST /api/volunteers/{id}/approve` or `/reject`, `POST /api/donors` | admin |

- A match looks at all open requests together, so a normal request cannot take a donor that a critical one needs. Only the matches of the chosen request are saved, after the validator has checked them.
- The hospital sees a short name, a masked phone and the main area until the donor accepts.
- Passwords are saved as scrypt hashes. The login cookie cannot be read by JavaScript.

Not done yet (100%): donor accept / decline, editing and cancelling requests, a limit on wrong logins, PostgreSQL for the online version.
