<!-- plan.md of one feature. Sections and order are those of tlc-spec-lean 3.4.0; "added" ones belong to this factory.
     [P1] spec writer, frozen by the operator's approval · [P3] planner. Keep every heading, also when the answer is `None - <why>`.
     Nobody writes the lines Approved, Settled, Break the plan, Review or Fix pass: the kernel keeps them in the ledger. -->
# Health endpoint

## Problem

The service has no address that states its health. `GET /healthz` answers 404 `{"error": "not found"}` today, like every
unknown path. Whoever wants to know whether the service runs has to call `GET /` and read a greeting as a sign of health.
Anyone who operates or monitors the service pays for that: a check breaks as soon as the greeting changes, and a check
that asks `/healthz` reports a running service as missing. The request gives no evidence of how often this happens or
what it costs.

When this ships, `GET /healthz` answers 200 `{"status": "ok"}` while the service runs, tells the caller nothing else
about it, and every other call gets the answer it gets today.

## Must never
<!-- [P1] harm and criterion · [P3] only the column Mechanism; until then it holds `P3` -->

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| The answer of `GET /` changes | P3 | 4 |
| The 404 for any other unknown path changes | P3 | 5 |
| The answer to another method on `/healthz` changes | P3 | 6 |
| The body of `GET /healthz` reveals anything beyond `{"status": "ok"}`, such as versions, host names, paths or settings | P3 | 1 |
| The headers of `GET /healthz` reveal versions, host names, paths or settings | P3 | 3 |

## External behavior
<!-- [P1] begins it with what it already tried, or leaves `None - P3` · [P3] completes and may change it. `assumed` blocks.
     What only the operator could answer: `doc`, evidence `operator, AD-004: "<their words>"`. -->

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| Python's `http.server` adds `Server: BaseHTTP/0.6 Python/3.12.3` and `Date` to every answer sent with `send_response` | sandbox | 2027-01-01: raw socket requests to the running service, Python 3.12.3; `/usr/lib/python3.12/http/server.py:503-504` |
| Python's `http.server` folds several leading slashes into one before the handler sees the path: `GET //` gets the answer of `GET /`, and `//healthz` reaches the handler as `/healthz` | sandbox | 2027-01-01: `GET //` answered 200 with the greeting; `/usr/lib/python3.12/http/server.py:337-342` |

## Existing tools
<!-- [P3] added. Open source first, then paid. The spec writer names what it found under Sources. -->

| Tool | Tried or read | Licence | Used, or why not |
| --- | --- | --- | --- |

## Shape
<!-- [P3] numbered path with (exists)/(new) · `sequenceDiagram` or `flowchart` with the same names · `erDiagram` with a `New:` line,
     or `Data: none - <why>` · states, or `States: none - <why>` · **Changes underneath** with the row `shared code` naming every caller -->

## Surface
<!-- [P3] HTTP routes only. A program without routes: `None - no route; see Commands` -->

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |

## Commands
<!-- [P3] added. Only what the criteria already promise, in one place. -->

| Command | Arguments and input | Output | Exit codes |
| --- | --- | --- | --- |

## Landing
<!-- [P3] one-way doors with the literal shape and the rejected way, or `None - <why nothing here is one-way>` -->

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |

## Criteria

### S1: A caller asks `/healthz` and learns that the service runs, and nothing else (P1)

**Acceptance Criteria**

1. WHEN a client sends `GET /healthz` THEN the system SHALL answer with status 200 and a body of exactly these 16 bytes: `{"status": "ok"}`
   - without any login → 200; asked twice in a row → the same status and body both times
2. WHEN the system answers `GET /healthz` THEN the system SHALL send the header `Content-Type: application/json`
3. WHEN the system answers `GET /healthz` THEN the system SHALL send exactly three headers: `Content-Type`, `Content-Length` and `Date`
   - `Server: BaseHTTP/0.6 Python/3.12.3`, which every answer carries today → absent from this answer

### S2: Every caller of today gets the answer of today (P1)

"As before this change" covers the status line, the names, order and values of the headers, and the body. Only the value
of `Date` may differ.

**Acceptance Criteria**

4. WHEN a client sends `GET /` THEN the system SHALL answer as before this change: 200, `Content-Type: application/json`, body `{"message": "hello from the sample service"}`, and the `Server` header still present
   - a path of several slashes only, such as `//` → the same answer as `GET /`, as before
5. IF a client sends `GET` for a path that is neither slashes only nor exactly `/healthz` THEN the system SHALL answer as before this change: 404, `Content-Type: application/json`, body `{"error": "not found"}`, and the `Server` header still present
   - `/nothing`, `/healthz/`, `/healthz?x=1`, `/HEALTHZ`, `/%68ealthz` → 404; `//healthz` → 404, although the library folds it into `/healthz`
6. IF a client sends a method other than `GET` to `/healthz` THEN the system SHALL answer as before this change: 501
   - `HEAD /healthz` → 501 `Unsupported method ('HEAD')`, no body; `POST /healthz` → 501 `Unsupported method ('POST')`

### S3: A reader of the README finds the endpoint (P1)

**Acceptance Criteria**

7. The README's table of calls SHALL hold a row for `GET /healthz` with the answer 200, `{"status": "ok"}`

## Edge cases
<!-- [P3] added. Time and dates, races, errors, a process that ends or hangs, sizes, malformed input, a second run. No open row. -->

| Case | Expected result, or criterion |
| --- | --- |

## Forgotten requirements

| Kind | Criterion, or does not apply, because |
| --- | --- |
| input limits | 5: a query, a trailing slash or another spelling is another path. Other limits do not apply, because the endpoint reads no input |
| partial failure | does not apply, because the answer is one fixed text and no step before it can half succeed |
| repeats | 1: a second call gets the same answer |
| access | 1: no login, as for `GET /`. The service listens on `127.0.0.1` only (`service/app.py:27`), and that stays |
| order | does not apply, because no call depends on an earlier one |
| data lifetime | does not apply, because nothing is stored |
| observability | does not apply, because the service already writes one log line for each request and nobody asked for more |
| failing dependencies | does not apply, because the service uses no other service, database or file to answer |
| state changes | does not apply, because the call changes nothing and the service has no states besides running and stopped |

## Live test

With the service started by `make run-background`:

```bash
test "$(curl -sS -w ' %{http_code}' http://127.0.0.1:8080/healthz)" = '{"status": "ok"} 200'
```

Exit code 0 means it works. On today's code it ends with 1.

## Out of scope

| Excluded | Why |
| --- | --- |
| Checks of dependencies, load or readiness behind the status | The request fixes one answer, and the service has no dependencies |
| `HEAD /healthz` | The request names `GET` only; `HEAD` keeps its 501 (6) |
| Removing the `Server` header from other answers | It reveals the Python version there too, but the operator wants those answers exactly as they are (4, 5) |
| A login or a rate limit for `/healthz` | Not requested; `GET /` has neither |
| `make smoke` also asking `/healthz` | Not requested; `make smoke` keeps checking `GET /` |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Which headers may stand beside the body, as the answer forbids "anything beyond" it | `Content-Type`, `Content-Length` and `Date` stay, `Server` goes | The first two describe the body. `Date` tells only the time and is in every answer today. `Server` names the Python version, which the answer forbids | n |

**Open questions:** open - whether `Date` may stay in the answer of `GET /healthz`; the default is that it stays (3)

## Answers

- Q1 (AD-901) What must never happen because of the new GET /healthz endpoint?: "Two things must never happen: the answer of any existing endpoint changes (GET / and the 404 for every other unknown path stay exactly as they are), and GET /healthz reveals anything beyond {"status": "ok"}, such as versions, host names, paths or settings." - criteria 1, 3, 4, 5, 6

## Differences from the source

None - the product matches the source

## Sources

- The operator's request "Add a health endpoint" (T-001) - binding - path, method, status, body, and that existing endpoints stay unchanged
- The operator's answer AD-901 - binding - what must never happen
- `service/app.py`, `tests/test_app.py`, `README.md` and `scripts/service.py` at `d1ae22f` - today's answers, also measured on the running service on 2027-01-01
- Existing tool: Python's `http.server`, already in use - it has no health endpoint of its own, but serves one fixed answer without a new package
- Existing tool: [py-healthcheck 1.10.1](https://pypi.org/project/py-healthcheck/), MIT - adds health routes to Flask or Tornado apps; this service uses neither, and the output its README shows lists each check's result beside the status
- Existing way without a change: `GET /` already answers 200 while the service runs - it does not give the path and body the request fixes
