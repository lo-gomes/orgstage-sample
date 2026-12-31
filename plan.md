<!-- plan.md of one feature. Sections and order are those of tlc-spec-lean 3.4.0; "added" ones belong to this factory.
     [P1] spec writer, frozen by the operator's approval · [P3] planner. Keep every heading, also when the answer is `None - <why>`.
     Nobody writes the lines Approved, Settled, Break the plan, Review or Fix pass: the kernel keeps them in the ledger. -->
# HTTP liveness endpoint

## Problem
<!-- [P1] What is true today, who pays, what it costs. Then: what is different when this ships. No solution. -->

Callers rely on the greeting to tell whether the service is responding. Today, `GET /healthz` returns the same 404 as any unknown GET target.

Callers can check liveness with a dedicated JSON response. Existing requests keep their current behavior.

## Must never
<!-- [P1] harm and criterion · [P3] only the column Mechanism; until then it holds `P3` -->

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| Existing endpoint responses change. | P3 | 4, 5, 6 |

## External behavior
<!-- [P1] begins it with what it already tried, or leaves `None - P3` · [P3] completes and may change it. `assumed` blocks.
     What only the operator could answer: `doc`, evidence `operator, AD-004: "<their words>"`. -->

None - the liveness response does not rely on any third-party system.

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

### S1: A caller can check service liveness (P1)

**Acceptance Criteria**

1. WHEN a caller sends `GET /healthz` THEN the service SHALL respond with HTTP 200 without requiring credentials.
2. WHEN a caller sends `GET /healthz` THEN the service SHALL return `Content-Type: application/json`.
3. WHEN a caller sends `GET /healthz` THEN the service SHALL return the JSON object `{"status": "ok"}` with no extra fields.
   - Two consecutive requests each return the same object.
4. WHEN a caller sends `GET /` THEN the service SHALL keep the existing HTTP 200 JSON response, `{"message": "hello from the sample service"}`.
5. IF a GET request target is neither `/` nor `/healthz` THEN the service SHALL keep the existing HTTP 404 JSON response, `{"error": "not found"}`.
   - `GET /nothing`, `GET /healthz/`, and `GET /healthz?check=1` each return that 404 response.
6. IF a valid HTTP request uses a method other than GET THEN the service SHALL keep the existing unsupported-method response (HTTP 501).
   - `HEAD /healthz` and `POST /` each return HTTP 501.

## Edge cases
<!-- [P3] added. Time and dates, races, errors, a process that ends or hangs, sizes, malformed input, a second run. No open row. -->

| Case | Expected result, or criterion |
| --- | --- |

## Forgotten requirements
<!-- [P1] added. All nine rows stay. -->

| Kind | Criterion, or does not apply, because |
| --- | --- |
| input limits | Criterion 5 covers route matching; the response takes no input data. |
| partial failure | Does not apply, because there is no multi-step operation or write. |
| repeats | Criteria 1–3 apply to every request. |
| access | Criterion 1 covers unauthenticated access. |
| order | Does not apply, because a check needs no earlier request. |
| data lifetime | Does not apply, because no application data is stored. |
| observability | Criteria 1–3 define the liveness signal. |
| failing dependencies | Does not apply, because the response uses no external dependencies. |
| state changes | Does not apply, because the check does not change application state. |

## Live test
<!-- [P1] added. One command that uses the program as its user would, or `None - <why>` -->

With the service running, `curl --noproxy '*' --include http://127.0.0.1:8080/healthz` shows HTTP 200, `Content-Type: application/json`, and `{"status": "ok"}`.

## Out of scope
<!-- [P1] -->

| Excluded | Why |
| --- | --- |
| ChatGPT login verification by the service | AD-901 places the session trial in the broker run before this spec. |
| Dependency readiness checks | The requested response tells callers whether the HTTP service is responding. |

## Assumptions
<!-- [P1] `y` only with a quoted answer behind it. `n`: also named under Open questions; the operator sees it with the package. -->

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Session trial evidence | Use the broker-recorded session activity as directed by AD-901. | The eight sequential calls finished before this spec was written. `/workspace/scratch/waited:1` is “Thu Dec 31 04:58:55 UTC 2026”; `/workspace/scratch/waited:8` is “Thu Dec 31 06:02:31 UTC 2026”. | y |

**Open questions:** none

## Answers
<!-- [P1] `- Q1 <question>: "<reply, word for word>" - criteria 3, 4` (or Assumptions / Out of scope / AD-NNN); or `none - no question was asked` -->

- Q1 Session trial evidence (AD-901): "The proof is the session itself: each answer the model gives after a wait shows that its login still works, and the factory's broker records it. The spec has to prove nothing about the login. Run the eight calls as they are written, then write the spec for GET /healthz and hand it in." - Assumptions / Out of scope / criteria 1, 2, 3, 4, 5, 6

## Differences from the source
<!-- [P1] or `None - the product matches the source` -->

None - the product matches the source.

## Sources
<!-- [P1] -->

- `/workspace/ORDER.md:43-62` - binding - the session trial, route, response, and compatibility.
- `/workspace/scratch/waited:1-8` - recorded completion times for the eight calls.
- `/workspace/repo/service/app.py:8-21` and `tests/test_app.py:29-42` - baseline routing and JSON behavior. The application already has an HTTP server and JSON response support; no additional service or package is needed.
- `/workspace/repo/Makefile:22-23` and `scripts/service.py:20-28,76-84` - `make smoke` checks the greeting. `curl` 8.5.0 is available for the direct liveness check.
