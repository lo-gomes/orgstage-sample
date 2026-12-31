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
| The answer of the existing endpoint `GET /` changes | P3 | 2 |
| A path that is not found today, other than `/healthz`, gets another answer | P3 | 3 |

## External behavior
<!-- [P1] begins it with what it already tried, or leaves `None - P3` · [P3] completes and may change it. `assumed` blocks.
     What only the operator could answer: `doc`, evidence `operator, AD-004: "<their words>"`. -->

None - P3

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
