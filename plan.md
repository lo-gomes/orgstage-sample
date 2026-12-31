<!-- plan.md of one feature. Sections and order are those of tlc-spec-lean 3.4.0; "added" ones belong to this factory.
     [P1] spec writer, frozen by the operator's approval · [P3] planner. Keep every heading, also when the answer is `None - <why>`.
     Nobody writes the lines Approved, Settled, Break the plan, Review or Fix pass: the kernel keeps them in the ledger. -->
# Health endpoint

## Problem
<!-- [P1] What is true today, who pays, what it costs. Then: what is different when this ships. No solution. -->

Today the running service has no successful response at the requested health-check address: `GET /healthz` returns the same `404` JSON response as an unknown path. A caller checking service availability therefore receives “not found” instead of confirmation that the service is responding. The source gives no measured operational cost.

When this ships, a caller can request `/healthz` and receive an HTTP 200 JSON health response, while callers of `/` and unknown paths see their existing responses.

## Must never
<!-- [P1] harm and criterion · [P3] only the column Mechanism; until then it holds `P3` -->

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| The existing `GET /` response changes in HTTP status, Content-Type, or JSON body. | P3 | 4, 5, 6 |
| The existing 404 JSON response for other paths changes in HTTP status, Content-Type, or JSON body. | P3 | 7, 8, 9 |

## External behavior
<!-- [P1] begins it with what it already tried, or leaves `None - P3` · [P3] completes and may change it. `assumed` blocks.
     What only the operator could answer: `doc`, evidence `operator, AD-004: "<their words>"`. -->

None - no third-party system is called; the response uses only local, in-process Python standard-library behavior.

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

### S1: Callers can confirm service health without changing existing GET responses (P1)

**Acceptance Criteria**

1. WHEN any HTTP client sends `GET /healthz` THEN the system SHALL respond with HTTP status `200`.
2. WHEN any HTTP client sends `GET /healthz` THEN the system SHALL respond with header `Content-Type: application/json`.
3. WHEN any HTTP client sends `GET /healthz` THEN the system SHALL respond with a JSON body that decodes to exactly `{"status": "ok"}`, with no additional fields.
4. WHEN an HTTP client sends `GET /` THEN the system SHALL preserve the existing HTTP status `200`.
5. WHEN an HTTP client sends `GET /` THEN the system SHALL preserve the existing header `Content-Type: application/json`.
6. WHEN an HTTP client sends `GET /` THEN the system SHALL preserve the existing JSON body, which decodes to exactly `{"message": "hello from the sample service"}`, with no additional fields.
7. WHEN an HTTP client sends a GET request whose request target is neither `/` nor `/healthz` THEN the system SHALL preserve the existing HTTP status `404`.
   - `/healthz/` → `404`; `/healthz?verbose=true` → `404`; `/healthz/extra` → `404`
8. WHEN an HTTP client sends a GET request whose request target is neither `/` nor `/healthz` THEN the system SHALL preserve the existing header `Content-Type: application/json`.
9. WHEN an HTTP client sends a GET request whose request target is neither `/` nor `/healthz` THEN the system SHALL preserve the existing JSON body, which decodes to exactly `{"error": "not found"}`, with no additional fields.

## Edge cases
<!-- [P3] added. Time and dates, races, errors, a process that ends or hangs, sizes, malformed input, a second run. No open row. -->

| Case | Expected result, or criterion |
| --- | --- |

## Forgotten requirements
<!-- [P1] added. All nine rows stay. -->

| Kind | Criterion, or does not apply, because |
| --- | --- |
| input limits | Criteria 7–9 cover every GET request target other than the two exact targets; examples include a trailing slash, query string, and descendant path. No other input is defined. |
| partial failure | Does not apply because the response is static and has no dependency calls or multi-step work. |
| repeats | Criteria 1–3 apply independently on every request; no repeat-specific result or stored state is defined. |
| access | Criteria 1–3 apply to any HTTP client, without an authentication or authorization requirement. |
| order | Does not apply because each response is independent and there is no sequence of operations. |
| data lifetime | Does not apply because the endpoint reads and writes no stored data. |
| observability | Does not apply because the request specifies only HTTP responses and adds no logging, metrics, or tracing contract. |
| failing dependencies | Does not apply because the endpoint has no external or stored-data dependency. |
| state changes | Does not apply because the endpoint changes no application or persistent state. |

## Live test
<!-- [P1] added. One command that uses the program as its user would, or `None - <why>` -->

`make run-background && python3 -c 'import http.client, json; c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=5); c.request("GET", "/healthz"); r = c.getresponse(); assert (r.status, r.getheader("Content-Type"), json.load(r)) == (200, "application/json", {"status": "ok"})'; result=$?; make stop; exit $result`

## Out of scope
<!-- [P1] -->

| Excluded | Why |
| --- | --- |
| Changes to non-GET methods | The request adds only `GET /healthz` and AD-901 binds the existing GET responses. |
| New authentication, rate limiting, persistence, metrics, or other capabilities | They were not requested and are unnecessary for the specified static health response. |

## Assumptions
<!-- [P1] `y` only with a quoted answer behind it. `n`: also named under Open questions; the operator sees it with the package. -->

None - the request, existing code, and AD-901 settle the required behavior without additional assumptions.

**Open questions:** none

## Answers
<!-- [P1] `- Q1 <question>: "<reply, word for word>" - criteria 3, 4` (or Assumptions / Out of scope / AD-NNN); or `none - no question was asked` -->

- Q1 What must never happen when GET /healthz is added?: "The existing GET / response and the existing 404 JSON response for other paths must never change in HTTP status, Content-Type, or JSON body." - criteria 4, 5, 6, 7, 8, 9

## Differences from the source
<!-- [P1] or `None - the product matches the source` -->

None - the product matches the source.

## Sources
<!-- [P1] -->

- Operator request, `/workspace/ORDER.md:41-55` - binding - defines `GET /healthz`, its 200 JSON response, preservation of existing endpoints, and the AD-901 safeguards.
- `/workspace/repo/service/app.py:8-21` - current behavior and existing tools - `BaseHTTPRequestHandler` dispatches GET requests, while `json.dumps` and `answer` already produce JSON bodies and the `application/json` Content-Type; no external package is needed.
- `/workspace/repo/tests/test_app.py:29-42` - current observable contract - confirms the exact status, Content-Type, and decoded JSON body for `/` and an unknown path.
- `/workspace/repo/README.md:3-8` - repository documentation - confirms the standard-library-only service and its existing GET responses.
- Live baseline on 2026-12-31 - `make run-background` followed by a direct `GET /healthz` returned `404 application/json {"error": "not found"}`; `make test` exited 0 with 3 passing tests.
