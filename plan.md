<!-- plan.md of one feature. Sections and order are those of tlc-spec-lean 3.4.0; "added" ones belong to this factory.
     [P1] spec writer, frozen by the operator's approval · [P3] planner. Keep every heading, also when the answer is `None - <why>`.
     Nobody writes the lines Approved, Settled, Break the plan, Review or Fix pass: the kernel keeps them in the ledger. -->
# Health endpoint

## Problem
<!-- [P1] What is true today, who pays, what it costs. Then: what is different when this ships. No solution. -->

The service has no address that only says "I am up". `GET /healthz` answers 404 `{"error": "not found"}` today.
Whoever watches the service has to call `GET /` and rely on its greeting text, which is content and not a health signal.
The request gives no evidence of the cost.

A cheaper way exists: `GET /` already answers 200, and `scripts/service.py` uses it to see that the service has started.
It is not proposed instead, because the request names the address and the answer it wants, and the change is small.

When this ships, whoever watches the service gets a fixed answer from `GET /healthz`, and every other call answers as before.

## Must never
<!-- [P1] harm and criterion · [P3] only the column Mechanism; until then it holds `P3` -->

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| The answer of the existing endpoint `GET /` changes | The branch for `/` stays first in `Handler.do_GET` and is not edited, nor are `GREETING` and `Handler.answer`; the new branch is reached only when the path is not `/` | 2 |
| A path that is not found today, other than `/healthz`, gets another answer | The new branch compares the whole path, query included, with `==`; everything else still falls into the unedited `else` that answers 404 | 3 |

## External behavior
<!-- [P1] begins it with what it already tried, or leaves `None - P3` · [P3] completes and may change it. `assumed` blocks.
     What only the operator could answer: `doc`, evidence `operator, AD-004: "<their words>"`. -->

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| Python's `http.server` hands the service the path with its query, so `/healthz?x=1` is not equal to `/healthz` | sandbox | 2026-12-31, Python 3.12.3, the service with the planned branch in a throwaway copy: `/healthz?x=1`, `/healthz?` and `/?x=1` → 404. https://docs.python.org/3/library/http.server.html: "If the query component of the URL is present, then `path` includes the query." |
| It reduces slashes repeated at the start to one before the service compares | sandbox | 2026-12-31, same run: `//healthz` and `///healthz` → 200 `{"status": "ok"}`, `//` → the greeting. Source: `/usr/lib/python3.12/http/server.py:341-342` |
| It answers a method without a `do_` function with 501 | sandbox | 2026-12-31, same run: `HEAD /healthz` and `POST /healthz` → 501, before and after the change |
| `ThreadingHTTPServer` answers each connection in its own thread | sandbox | 2026-12-31, same run: `GET /healthz` → 200 while another client held an open connection and sent nothing |

## Existing tools
<!-- [P3] added. Open source first, then paid. The spec writer names what it found under Sources. -->

| Tool | Tried or read | Licence | Used, or why not |
| --- | --- | --- | --- |
| Python's `http.server` | Read its documentation and the 3.12.3 source; ran it | PSF License 2 | Used, already in place. It has no health route, so the service adds one branch |
| `py-healthcheck` 1.10.1 | Installed and ran `HealthCheck().run()` on 2026-12-31 | MIT | Not used. Its answer is `{"hostname": …, "status": "success", "timestamp": …, "results": []}`, which breaks criterion 1. Its routes are made for Flask and Tornado, and it would be the service's first runtime package |
| Paid uptime services | Not tried | - | Not used. They call a health address; they do not provide one |

## Shape
<!-- [P3] numbered path with (exists)/(new) · `sequenceDiagram` or `flowchart` with the same names · `erDiagram` with a `New:` line,
     or `Data: none - <why>` · states, or `States: none - <why>` · **Changes underneath** with the row `shared code` naming every caller -->

This reuses `Handler.answer`, which already writes status, `Content-Type`, `Content-Length` and JSON.
The rule that picks the answer runs in `Handler.do_GET`, which `tests/test_app.py` reaches through real HTTP calls.

1. `GET <path>` -> `http.server` (exists) - reads the request, reduces slashes repeated at the start to one, hands on the path with its query
2. `Handler.do_GET` (exists) - compares the whole path: `/` → 200 greeting; `/healthz` → 200 status ok (door 1); anything else → 404 not found
3. `Handler.answer` (exists) - out: status, headers and the JSON body; nothing is stored

```mermaid
flowchart LR
    C[client] -->|"1. GET path"| H[http.server]
    H -->|"2. path with query"| D{Handler.do_GET}
    D -->|"/"| G["200 greeting"]
    D -->|"/healthz (new)"| K["200 status ok"]
    D -->|"anything else"| N["404 not found"]
    G --> A["3. Handler.answer"]
    K --> A
    N --> A
    A --> C
```

Data: none - the answer is a fixed text and nothing is read or stored

States: none - the service holds no state, and the feature reads nothing from outside

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | `/healthz` was a path that is not found, now it is found - nobody in the repository calls it today (`grep -rn healthz .` finds nothing) |
| stored data | nothing to migrate |
| readers | `README.md`: the table gets the row below, between the row for `GET /` and the row for any other path (A1) |
| shared code | `Handler.do_GET` gets one more branch - callers (`grep -rnE "do_GET\|Handler" service scripts tests`): only `http.server`, through `serve` (`service/app.py:28`); `tests/test_app.py:58` names `Handler` and stays right. `scripts/service.py:24` calls `GET /`, whose answer stays (criterion 2) |

The new row of `README.md`, word for word:

```
| `GET /healthz` | 200, `{"status": "ok"}` |
```

## Surface
<!-- [P3] HTTP routes only. A program without routes: `None - no route; see Commands` -->

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /healthz` | nothing | `{"status": "ok"}` as `application/json` | `200` | anyone who reaches 127.0.0.1:8080, as for `GET /` |

## Commands
<!-- [P3] added. Only what the criteria already promise, in one place. -->

None - no command is added or changed; see Surface

## Landing
<!-- [P3] one-way doors with the literal shape and the rejected way, or `None - <why nothing here is one-way>` -->

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. The address and answer that watchers bind to | `GET /healthz` → 200, `{"status": "ok"}`, no further field | The answer of `py-healthcheck`: it adds host name, time and results, which criterion 1 calls wrong |

- Nothing else in this change is hard to reverse
- How it is built: one more `elif` in `Handler.do_GET`. Two other ways were dropped:
  - A table of paths and answers would rewrite the working branches for `/` and 404 to add a single path.
  - Taking the path apart with `urllib.parse` would drop the query, so `/?x=1` would answer 200 instead of 404 (criterion 3).

## Criteria
<!-- [P1] numbered through all slices, never renumbered; a later round appends -->

### S1: a watcher sees that the service is up, and nothing else changed (P1)

**Acceptance Criteria**

1. WHEN a client sends `GET /healthz` THEN the system SHALL answer status 200 with `Content-Type: application/json` and a body that, read as JSON, equals `{"status": "ok"}`
   - `{"status": "ok"}` → right; `{"status": "ok", "uptime": 5}` → wrong, a field too many
2. WHEN a client sends `GET /` THEN the system SHALL answer as today: status 200 with `Content-Type: application/json` and a body that, read as JSON, equals `{"message": "hello from the sample service"}`
3. IF a client sends `GET` with a path, query included, other than exactly `/` or `/healthz` THEN the system SHALL answer as today: status 404 with `Content-Type: application/json` and a body that, read as JSON, equals `{"error": "not found"}`
   - `/nothing` → 404; `/healthz/` → 404; `/healthz?x=1` → 404; `/?x=1` → 404
   - slashes repeated at the start count as one, as today: `//` → the answer of criterion 2; `//healthz` → the answer of criterion 1

## Edge cases
<!-- [P3] added. Time and dates, races, errors, a process that ends or hangs, sizes, malformed input, a second run. No open row. -->

| Case | Expected result, or criterion |
| --- | --- |
| Time and dates | Do not matter: the body holds no time and nothing expires |
| Overlap and races | Each call gets the answer of criterion 1; there is no shared state. Seen: 100 calls, 20 at a time, all the same |
| Errors and refusals | The new branch has no step that can fail. `HEAD` and `POST` on `/healthz` answer 501, as today |
| Service has ended | Nobody answers: the connection is refused, and `curl` ends with exit code 7. That is the signal that the service is down |
| Another client hangs | `GET /healthz` still answers 200, because each connection has its own thread |
| Limits and sizes | A request line over 65,536 bytes gets 414 from `http.server`, as today |
| Beginnings of the address: `/health`, `/h` | 404, criterion 3 |
| Near misses: `/healthz/`, `/healthz?x=1`, `/healthz?`, `/healthz/x`, `/healthzz`, `/HEALTHZ`, `/%68ealthz` | 404, criterion 3 |
| Repeated slashes at the start: `//healthz`, `//` | The answers of criteria 1 and 2 |
| Full address in the request line: `GET http://127.0.0.1/healthz` | 404 as today, criterion 3: the path handed on is not exactly `/healthz` |
| Malformed request line | Refused by `http.server` before the service sees it, as today |
| Second run | The same call gets the same answer; `make run-background` run again restarts the service, as today |

## Forgotten requirements
<!-- [P1] added. All nine rows stay. -->

| Kind | Criterion, or does not apply, because |
| --- | --- |
| input limits | criterion 3: only the exact path `/healthz` counts; the call takes no other input |
| partial failure | does not apply, because the call is one fixed answer without steps |
| repeats | does not apply, because the call changes nothing, so each repeat gets the answer of criterion 1 |
| access | does not apply, because the service has no access control and the request asks for none; it listens on 127.0.0.1 only (`service/app.py:27`) |
| order | does not apply, because no call depends on an earlier one |
| data lifetime | does not apply, because nothing is stored |
| observability | does not apply, because the service already prints a line for each request it answers (`service/app.py:23`) and the request asks for nothing more |
| failing dependencies | does not apply, because the service calls no other system; `ok` says that the service answers |
| state changes | does not apply, because the service holds no state |

## Live test
<!-- [P1] added. One command that uses the program as its user would, or `None - <why>` -->

With the service running (`make run-background`):

`curl -fsS -w '\n%{http_code} %{content_type}\n' http://127.0.0.1:8080/healthz`

It prints `{"status": "ok"}`, then `200 application/json`, and ends with exit code 0. Today it ends with exit code 22, because the answer is 404.

## Out of scope
<!-- [P1] -->

| Excluded | Why |
| --- | --- |
| Methods other than `GET` on `/healthz` | The request names `GET` only. `HEAD` and `POST` answer 501 today and stay so. |
| Checks behind the answer, such as disk, memory or other systems | The request fixes the answer, and the service depends on nothing. |
| `make smoke` and the start script calling `/healthz` | Not requested. Both call `GET /`, which stays as it is. |

## Assumptions
<!-- [P1] `y` only with a quoted answer behind it. `n`: also named under Open questions; the operator sees it with the package. -->

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| A1: the README describes the new call | The table in `README.md` gets a row for `GET /healthz` | `README.md:8` says that every path but `/` answers 404, which is untrue once this ships | n |
| A2: *Must never* is complete | It holds only what "Keep existing endpoints unchanged." says | The call stores nothing, calls nothing and returns a fixed text, so no further harm was found | n |

**Open questions:** A1 and A2 stand as defaults, open to correction when the plan is approved.

## Answers
<!-- [P1] `- Q1 <question>: "<reply, word for word>" - criteria 3, 4` (or Assumptions / Out of scope / AD-NNN); or `none - no question was asked` -->

none - no question was asked

## Differences from the source
<!-- [P1] or `None - the product matches the source` -->

None - the product matches the source

## Sources
<!-- [P1] -->

- The operator's request R-002 - binding - "Add GET /healthz returning HTTP 200 with JSON {"status": "ok"}." → criterion 1; "Keep existing endpoints unchanged." → criteria 2 and 3
- The service as it runs at commit `d1ae22f` (2026-12-31, `make run-background`, then `curl`) - settles today's answers in criteria 2 and 3 and under *Out of scope*
- `service/app.py:9-13` - paths are compared exactly, the query included
- Python 3.12.3, `http/server.py:341-342` - reduces slashes repeated at the start to one before the service sees the path; seen on 2026-12-31: `GET //` → 200, `GET //healthz` → 404
- Existing tool: Python's `http.server`, https://docs.python.org/3/library/http.server.html - already in use; its documentation describes no health route
- Existing tool: `py-healthcheck` 1.10.1, MIT, https://pypi.org/project/py-healthcheck/ - made for Flask or Tornado apps; this service uses neither
