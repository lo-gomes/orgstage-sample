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

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| The answer of `GET /` changes | The check for `/` stays first and as it is, and `Handler.answer`, which sends this answer, is not edited. The new `send_error` hands every refusal of a call that is not a health call to the library unchanged | 4 |
| The 404 for any other unknown path changes | One check decides what a health call is: the library has accepted the request line, its method is `GET`, and its second word, as the client sent it, is `/healthz`. Every other path falls through to today's `else`, sent by the unedited `Handler.answer` | 5 |
| The answer to another method on `/healthz` changes | `Handler` gets no further `do_` method, so the library refuses with 501 through `send_error`. The check asks for `GET`, so this refusal goes out unchanged | 6 |
| The body of `GET /healthz` reveals anything beyond `{"status": "ok"}`, such as versions, host names, paths or settings | The body is a constant in the code. Once the library has accepted the request line, its error pages no longer answer a health call, because `send_error` gives the health answer instead | 1 |
| The headers of `GET /healthz` reveal versions, host names, paths or settings | A health call has one answer on both ways out, `do_GET` and `send_error`. It does not go through `send_response`, the only place that adds `Server`, and names its three headers itself | 3 |

## External behavior

All source lines are in `/usr/lib/python3.12/http/server.py`, Python 3.12.3.

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| Python's `http.server` adds `Server: BaseHTTP/0.6 Python/3.12.3` and `Date` to every answer sent with `send_response` | sandbox | 2027-01-01: raw socket requests to the running service; lines 503-504 |
| It folds several leading slashes of `path` into one before the handler sees it: `GET //` gets the answer of `GET /`, and `//healthz` arrives as `/healthz`. `requestline` keeps the path as sent | sandbox | 2027-01-01: `GET //` answered 200 with the greeting; the prototype, which reads `requestline`, gave `//healthz` and `///healthz` today's 404; lines 283 and 341-342 |
| `command` holds the method only once the library has accepted the whole request line. While it refuses that line, `command` is `None` (400 and 505) or empty (414) | sandbox | 2027-01-01: `GET /healthz` followed by `HTTP/2.0`, by `junk`, by `x HTTP/1.1` and by 66,000 spaces: raw answers and log lines equal before and after the prototype; lines 278, 335 and 408 |
| After it has accepted the request line of a `GET`, the library refuses only with 431: for 100 headers or more, as it counts the blank line too, or a header line over 65,536 bytes. It does so through `send_error`, which adds `Server` | sandbox | 2027-01-01: today `GET /healthz` gets 404 with 99 headers and 431 with 100, 404 with a header line of 65,536 bytes and 431 with 65,537; with `send_error` overridden, 101 headers and a header line over the limit get the health answer; lines 345-359, and `/usr/lib/python3.12/http/client.py` lines 223-239; [documented method](https://docs.python.org/3.12/library/http.server.html) |
| The library calls `do_GET` once the headers end with a blank line or the client closes its sending side. It calls `send_error` with 431 as soon as a limit is passed, without waiting for that end | sandbox | 2027-01-01: `GET /healthz HTTP/1.1` without a blank line, today and with the prototype: with 1 header no answer within 1 second, then the answer after the close; with 101 headers or a header line over 65,536 bytes the answer at once |
| Whether the form HTTP/0.9, which names no version, needs an answer of its own | doc | operator, AD-902: "HTTP/0.9 is out of scope, nothing has to be planned or tested for it." |
| A client still gets the whole answer if the library stopped reading its headers early | sandbox | 2027-01-01, on the loopback address under Linux: 600 of 600 calls with 101 headers or a header line of 65,603 bytes. At 20 MB of headers the client's sending breaks off, as today, and the answer could still be read in 5 of 5 calls |
| `send_response_only` writes the status line alone: no `Server`, no `Date`, and no log line | sandbox | 2027-01-01: raw answer of the prototype; lines 506-518; [documented method](https://docs.python.org/3.12/library/http.server.html) |
| A method without its own `do_` method gets 501 from the library | sandbox | 2027-01-01: `HEAD`, `POST`, `PUT`, `DELETE`, `OPTIONS` and `get` on `/healthz`, each plain and with 101 headers: raw answers equal before and after the prototype; lines 417-422 |
| `mutmut`, the project's fault tool, runs the tests from a copy in `mutants/` that holds `tests/` but not `README.md` | sandbox | 2027-01-01: a test that opened `README.md` in the folder above `tests/` ended its run with `FileNotFoundError`; one that searches upwards from its own file passed |

## Existing tools

| Tool | Tried or read | Licence | Used, or why not |
| --- | --- | --- | --- |
| Python's `http.server` 3.12.3 | Tried: a prototype on it meets criteria 1 to 6, also with more headers than the library accepts | PSF License 2 | Used. It already runs the service, and one fixed answer needs nothing more |
| [py-healthcheck 1.10.1](https://pypi.org/project/py-healthcheck/) | Read its page | MIT | Not used. It adds routes to Flask or Tornado, and this service uses neither. Its output lists the result of each check, which the operator forbids |
| A paid monitoring service | Not looked at | - | Not used. It would ask this address, not provide it |

## Shape

It reuses the handler and the server that run today. It adds one check, one answer and one override of `send_error`. The
rules run in `Handler`, which `tests/test_app.py` reaches over a real connection.

The rule: a health call is a request line that the library accepted, with the method `GET` and the path `/healthz` as
sent. In code: `command` is `GET`, and the second word of `requestline` is `/healthz`. Headers never change its answer.
A request line that the library refuses or does not read to its end is no health call and keeps today's refusal.

1. `<request line and headers>` -> `http.server` (exists) - parses them, then calls `do_GET`, or `send_error` if it refuses the call
2. `Handler.do_GET` (exists) - `path` is `/`: the greeting, as today. Otherwise, a health call: step 4. Otherwise: 404, as today
3. `Handler.send_error` (new, overrides the library's) - a health call, so its headers were refused: step 4. Otherwise: the library's own `send_error`, with the same arguments
4. Health answer in `Handler` (new) - writes one log line with 200, then the status line, `Date`, `Content-Type`, `Content-Length` and the fixed body
5. out: 200 `{"status": "ok"}`; nothing is stored

```mermaid
sequenceDiagram
    participant C as Client
    participant L as http.server
    participant D as Handler.do_GET
    participant E as Handler.send_error
    participant H as Health answer
    C->>L: 1. request line and headers
    alt the library accepts the call
        L->>D: 2. do_GET
        alt path is /
            D-->>C: 200 greeting, as today
        else health call
            D->>H: 4. send the health answer
        else any other path
            D-->>C: 404, as today
        end
    else the library refuses the call
        L->>E: 3. send_error
        alt health call, only its headers are refused
            E->>H: 4. send the health answer
        else any other call, or the request line is refused
            E-->>C: the library's refusal, as today
        end
    end
    H-->>C: 5. 200 {"status": "ok"}, without Server
```

Data: none - the answer is fixed and nothing is stored

States: none - the service has no states besides running and stopped, and reads none from outside

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | `/healthz` was an unknown path and is now a known one. Nothing in the repository asks for it (`grep -rn healthz`: no hit) |
| stored data | nothing to migrate |
| readers | the README's table of calls (7) |
| shared code | `Handler.do_GET` gets one branch, and `Handler` overrides `send_error`. Callers (`grep -rnE "do_GET\|Handler\|send_error"`): only the library, through `serve` in `service/app.py:28`. The library calls `send_error` for every refusal of any call (4, 5, 6). Who asks over HTTP: `scripts/service.py:24` with `GET /` (4), `tests/test_app.py` with `/` and `/nothing` (4, 5). `Handler.answer` is not changed |

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /healthz` | nothing | `{"status": "ok"}` | `200` | anyone who can reach the service |

## Commands

None - no command is added or changed; see Surface

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| The answer that monitors will rely on | `GET /healthz` → 200, `Content-Type: application/json`, `{"status": "ok"}` | More fields, such as a version or uptime: the operator forbids anything beyond the status |

- Nothing else in this change is hard to reverse
- Rejected: a health answer also where the library refuses the request line. After 65,537 bytes the library stops reading, so `/healthz` and `/healthz/` can look the same there (5), and the 400 and 505 are answers of today
- Rejected: comparing `path`. It would give `//healthz` a 200 (5)
- Rejected: only a branch in `do_GET`. With 100 headers or more the library's 431 would answer and name the Python version (1, 3)
- Rejected: raising the library's limit of 100 headers. It is one value for the whole process, so `GET /` with many headers would answer differently (4)
- Rejected: an empty `version_string` or an overridden `send_header` to drop `Server`. The first acts on every answer (4, 5, 6), and both leave the 431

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

| Case | Expected result, or criterion |
| --- | --- |
| Time and dates | `Date` holds the current time in GMT, made by the library as in every other answer (3). Nothing else depends on time |
| Two calls at once | Each gets the full answer. Each request has its own thread and handler, and they share only a constant |
| A second call | The same status and body (1) |
| An error or refusal | Refused headers do not stop a health call: it gets the health answer (1, 2, 3). Every other refusal (400, 414, 431, 501, 505) stays as it is, `Server` included |
| The client leaves before the answer is sent | As for `GET /` today: that one thread ends, and the service goes on |
| The service is stopped or hangs | No answer, so the caller sees a failed connection or its own time limit. No 200 comes from a service that does not run |
| `GET /healthz` with 100 headers or more, or with a header line over 65,536 bytes | The health answer (1, 2, 3) |
| Any other call with 100 headers or more, or with a header line over 65,536 bytes | 431 from the library, as before |
| A request line over 65,536 bytes, whatever it holds, also `/healthz` and then spaces | 414 from the library, as before. The library never reads the line to its end, so the path is not known |
| Headers of many megabytes | The health answer, sent once the library stops reading. The client's sending may break off, as for any refused call today |
| `GET /healthz` whose headers do not end | Below the library's header limits: no answer until the client sends the blank line or closes its sending side, as for every call today. Once a limit is passed: the health answer at once, where today's 431 comes at once. Other calls go on |
| A query, a trailing slash, other letters, an encoded letter, several leading slashes, `#x`, or a full address as path | 404, as before (5) |
| Four or more words in the request line, such as `GET /healthz x HTTP/1.1` | 400 from the library, as before. This is not a call of `/healthz` |
| `GET /healthz` with a version the library refuses, such as `HTTP/2.0`, or a word that is no version | The library's bare error page for 505 or 400, as before. It names no version of the service |
| Several spaces between the words of the request line | The library splits at any run of spaces, so the path is `/healthz` and gets the health answer |
| A call in the form HTTP/0.9, which names no version | Out of scope (AD-902): nothing is planned or tested for it |
| A request with a body or a login header | Both are ignored, as for `GET /`; the answer is the same (1) |
| The log | One line for each health call, with the status 200, written before the answer goes out. No line with a refusal's code stands beside it |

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
