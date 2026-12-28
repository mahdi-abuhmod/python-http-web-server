# Python HTTP Web Server

An academic team project for **Computer Networks (ENCS3320)** at Birzeit University. The project explores how HTTP requests and responses work directly over TCP sockets instead of relying on a web framework.

## What the project demonstrates

- HTTP/1.1 request parsing, GET and POST handling, response codes and redirects.
- A threaded Python TCP server serving bilingual Arabic and English HTML pages and CSS.
- Basic account registration, login, cookie-based sessions, protected pages and logout.
- Local request logging and error handling.

## Run locally

Requires Python 3.10 or newer; only the Python standard library is used.

```bash
python3 server.py
```

Open http://127.0.0.1:8099/en in your browser. Register a **fictional test account**, try logging in, visit the protected page, then log out. Stop the server with Ctrl+C.

The server binds to the loopback address. Run it only on your own machine with synthetic data. User records, if created, are stored in a local `data.txt` file that is excluded from version control.

## Functional checks

During portfolio preparation, 13 local request checks passed using temporary synthetic account data. They covered pages and CSS (5), registration and login (4), and session access and logout (4). This is a basic functional check, not a security audit, performance benchmark, or proof of production readiness.

## Learning scope and limitations

This is an early academic exercise in networking and web protocols, not a production-ready authentication service. It uses plaintext HTTP and a basic unsalted SHA-256 password hash; it also requires stronger file-path restrictions, input validation and session protections before any real deployment. Do not expose it to other devices or use real credentials.

The code is from a three-student coursework project. This private portfolio copy has been cleaned of personal identities, existing account data and images, and restricted to localhost. The individual author of each component is not established; no sole authorship is claimed. Review the course sharing rules and obtain team permission before making the repository public.

