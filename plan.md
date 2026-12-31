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
| The existing `GET /` response changes in HTTP status, Content-Type, or JSON body. | Keep the `GREETING` body and unchanged `Handler.answer` response path, and select exact `/` by equality with the original request target `self.requestline.split()[1]`, not parser-normalized `self.path`. The unchanged root-response test guards criteria 4–6; repeated-leading-slash targets go to the fallback tests for criteria 7–9. | 4, 5, 6 |
| The existing 404 JSON response for other paths changes in HTTP status, Content-Type, or JSON body. | Use one original-target value for an exact-match allowlist of only `/` and `/healthz`, then leave the final `else` and its response unchanged. Never select from `self.path`, lower-case, decode, strip, or normalize the target. Response tests for criteria 7–9 include root and health repeated-leading-slash, case-variant, query, descendant, and percent-encoded lookalikes. | 7, 8, 9 |

## External behavior
<!-- [P1] begins it with what it already tried, or leaves `None - P3` · [P3] completes and may change it. `assumed` blocks.
     What only the operator could answer: `doc`, evidence `operator, AD-004: "<their words>"`. -->

None - no third-party system is called; the response uses only local, in-process Python standard-library behavior.

## Existing tools
<!-- [P3] added. Open source first, then paid. The spec writer names what it found under Sources. -->

| Tool | Tried or read | Licence | Used, or why not |
| --- | --- | --- | --- |
| Python standard library: `http.server`, `json`, and `http.client` | Read `service/app.py:1-30` and `tests/test_app.py:1-58`; ran `make test` and `make lint` separately on 2026-12-31 (each exit 0; 3 passed; lint nothing found). Read Python 3.12.3 `BaseHTTPRequestHandler.parse_request` with `inspect.getsource`, confirming its leading-`//` rewrite and preserved `requestline`. A raw-socket baseline against the real server confirmed `/healthz` returns 404, `//`, `///`, and `////` currently return the root greeting, and `/HEALTHZ`, `/Healthz`, and `//healthz` return 404. Read the licence at https://docs.python.org/3/license.html (HTTP 200). | Python Software Foundation License Version 2 | Used: the existing handler already retains the original request target, dispatches GET, and serializes JSON; `http.client` already tests real responses. No HTTP framework or custom parser is needed. |
| pytest | Ran `make test` on 2026-12-31 (exit 0, 3 passed); `requirements-dev.txt:1` pins pytest 9.0.2. Installed distribution metadata reports `License-Expression: MIT`; https://docs.pytest.org/en/stable/license.html was refused by outbound policy, so no documentation claim is based on it. | MIT | Used as the existing test runner; the established fixture and response helper cover the new route without another test package. |

No paid tool is needed because the existing open-source runtime and test runner cover the whole change.

## Shape
<!-- [P3] numbered path with (exists)/(new) · `sequenceDiagram` or `flowchart` with the same names · `erDiagram` with a `New:` line,
     or `Data: none - <why>` · states, or `States: none - <why>` · **Changes underneath** with the row `shared code` naming every caller -->

This reuses the existing `BaseHTTPRequestHandler` dispatch and `Handler.answer` JSON response path instead of adding a router or a second response writer. The outcome rules are exact original-request-target choices in `Handler.do_GET`, which the existing tests reach through a real HTTP server.

1. An HTTP client's GET request target -> `service.app.Handler` (exists) - the standard-library server parses the request and invokes `do_GET`; its original request line retains the target even when the parser rewrites a leading `//` in `self.path`.
2. `service.app.Handler.do_GET` (exists) - obtain the original target once as `self.requestline.split()[1]`; exact `/` selects the unchanged greeting, exact `/healthz` selects status 200 and a static body decoding to `{"status": "ok"}`, and every other target selects the unchanged fallback. No branch uses normalized `self.path`.
3. `service.app.Handler.answer` (exists) - serializes the selected body and emits the status, `Content-Type: application/json`, and content length; out: the HTTP response, with nothing persisted or sent elsewhere.

```mermaid
sequenceDiagram
    participant C as HTTP client
    participant H as service.app.Handler
    participant A as service.app.Handler.answer
    C->>H: 1. GET request target
    H->>H: 2. do_GET selects the exact target branch
    H->>A: 3. status and static body
    A-->>C: 3. HTTP JSON response
```

Data: none - the endpoint reads and writes no stored data.

States: none - each response is independent and static; no entity or screen changes state.

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | none - no domain term or meaning changes |
| stored data | nothing to migrate; no stored data exists in this path |
| readers | none - no stored data or runtime reader changes; documentation is outside this task because no criterion requires it |
| shared code | `Handler.do_GET` selects both exact `/` and new exact `/healthz` from the original request target; `Handler.answer(self, status, body)` and `serve(host="127.0.0.1", port=8080)` keep their signatures and response behavior. `grep -R -n -E 'Handler|answer\(|GREETING|do_GET|serve\(' service tests scripts README.md` finds `service/app.py:28` passing `Handler` to `ThreadingHTTPServer`, which dispatches `do_GET`; `service/__main__.py:4` calling `serve`; and `tests/test_app.py:24-25,48-58` substituting the server and checking that entry point. The HTTP tests at `tests/test_app.py:29-42` exercise `do_GET` and `answer`; there are no other repository callers. |

## Surface
<!-- [P3] HTTP routes only. A program without routes: `None - no route; see Commands` -->

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /healthz` | Exact original request target `/healthz` only, with no query string; no headers or body are used | JSON decoding to exactly `{"status": "ok"}`, with `Content-Type: application/json` | `200` | Anyone |

## Commands
<!-- [P3] added. Only what the criteria already promise, in one place. -->

None - no command is added or changed; the existing `make test` and the Live test command exercise the route.

| Command | Arguments and input | Output | Exit codes |
| --- | --- | --- | --- |

## Landing
<!-- [P3] one-way doors with the literal shape and the rejected way, or `None - <why nothing here is one-way>` -->

None - exact-original-target dispatch in the existing handler is reversible, adds no dependency, and touches no stored data. A routing framework was rejected because it would add a dependency and rewrite working dispatch for one static route. Selecting either route from `self.path` was rejected because the parser rewrites leading `//`, including turning `//` into `/`; lower-casing, URL decoding, parsing, or normalization was rejected because it could accept case-variant, query-bearing, or percent-encoded lookalikes, violating criterion 7.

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
| Time and dates | Responses contain no clock-derived value and do not vary by time or date; criteria 1–9 hold on every request. |
| Overlap and races | Existing `ThreadingHTTPServer` requests remain independent; the static bodies are not mutated and no shared state is added, so concurrent requests receive their own criterion 1–9 response. |
| Errors and refusals | `/healthz/`, `/healthz?verbose=true`, `/healthz/extra`, `//healthz`, `///healthz`, `/health%7A`, `/%68ealthz`, `/HEALTHZ`, `/Healthz`, `//`, `///`, `////`, and every other GET target except exact `/` and `/healthz` return the 404 JSON response in criteria 7–9. Non-GET behavior is unchanged and out of scope. |
| Process ends or hangs | No process management, dependency call, retry, or blocking work is added; existing start and stop behavior remains unchanged. A stopped service has no health response, while a running service returns the static response without waiting on another system. |
| Limits and sizes | No feature-specific limit, request-body read, or response-size change is introduced beyond the small static JSON body; request-target routing follows criteria 1–9 without a new bound. |
| Missing or malformed input | Existing `BaseHTTPRequestHandler` parsing remains before `do_GET` and is not changed. A valid GET with an absent health target uses criteria 4–9; malformed HTTP keeps the parser's existing refusal behavior rather than entering the health branch. |
| Second run and repeated requests | Repeating the same request or restarting the service gives the same stateless status, Content-Type, and JSON body required by criteria 1–9; no initialization or cleanup state is added. |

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
