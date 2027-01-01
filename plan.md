<!-- plan.md of one feature. Sections and order are those of tlc-spec-lean 3.4.0; "added" ones belong to this factory.
     [P1] spec writer, frozen by the operator's approval · [P3] planner. Keep every heading, also when the answer is `None - <why>`.
     Nobody writes the lines Approved, Settled, Break the plan, Review or Fix pass: the kernel keeps them in the ledger. -->
# Health endpoint

## Problem
<!-- [P1] What is true today, who pays, what it costs. Then: what is different when this ships. No solution. -->

The service already returns the requested health response, but the README says every GET path other than `/` and `/healthz` returns 404. Readers are misinformed about slash-only paths, which also return the greeting. The request gives no further evidence of cost.

After this change readers can see that slash-only addresses also return the greeting, without changing the service.

## Must never
<!-- [P1] harm and criterion · [P3] only the column Mechanism; until then it holds `P3` -->

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| Existing endpoints change their responses. | One branch in `do_GET` compares the path as the caller sent it: `self.requestline.split()[1] == "/healthz"`. `self.path` is not used for it, because the standard library has already shortened `//healthz` to `/healthz` there. Root, fallback, `answer` and the dispatch of all other methods stay as they are; no other `do_*` is added. `Handler` does not set `protocol_version`, so answers stay HTTP/1.0 and the server ends the connection after each. | 3, 4, 5 |

## External behavior
<!-- [P1] begins it with what it already tried, or leaves `None - P3` · [P3] completes and may change it. `assumed` blocks.
     What only the operator could answer: `doc`, evidence `operator, AD-004: "<their words>"`. -->

No third-party system is involved. The design relies on this behavior of Python's own `http.server`:

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| `self.path` has its leading slashes shortened to one before `do_GET` runs, so `//healthz` arrives there as `/healthz`. | test | Python 3.12.3, `http/server.py:341-342`. 2026-12-31: with a `self.path` branch, `GET //healthz` answered 200 and `test_other_get_paths_remain_not_found` failed. |
| `self.requestline` holds the line as sent. The parser cuts it with a bare `split()` and refuses anything but two or three words, so `split()[1]` always exists in `do_GET` and is the path as sent. | test | Python 3.12.3, `http/server.py:281-284,322-326`. 2026-12-31: with this branch `GET /healthz` answered 200 and `GET //healthz` 404, also with tabs or two spaces between the words. |
| `protocol_version` is `HTTP/1.0` unless the handler sets it. The status line then says HTTP/1.0 and the server closes the connection after one answer, also when the caller sent HTTP/1.1 without `Connection: close`. | test | Python 3.12.3, `http/server.py:280,313-314,634`. 2026-12-31: `GET /`, `GET /nothing` and `POST /` did so on the shipped program. With `HTTP/1.1` set, the two GET connections stayed open. |
| `self.path` keeps a fragment and an empty query as the caller sent them. | test | 2026-12-31, raw requests to the shipped program: `/healthz#x`, `/#x` and `/?` answered 404. |

## Existing tools
<!-- [P3] added. Open source first, then paid. The spec writer names what it found under Sources. -->

| Tool | Tried or read | Licence | Used, or why not |
| --- | --- | --- | --- |
| Python standard library `http.server` and `json` | Existing implementation `service/app.py:2-21`; [HTTP server documentation](https://docs.python.org/3/library/http.server.html) describes method dispatch, `requestline` and query-inclusive `path`. | [PSF License v2](https://docs.python.org/3/license.html) | Reuse existing server and JSON helper; no new framework or paid tool needed. Documentation warns `http.server` is not recommended for production; changing the existing server is outside this request. |

## Shape
<!-- [P3] numbered path with (exists)/(new) · `sequenceDiagram` or `flowchart` with the same names · `erDiagram` with a `New:` line,
     or `Data: none - <why>` · states, or `States: none - <why>` · **Changes underneath** with the row `shared code` naming every caller -->

Reuse the existing standard-library HTTP server and JSON response helper. The exact-match rule runs in `Handler.do_GET`, reached by the existing HTTP tests.

1. `service/__main__.py` (exists) calls `service/app.py` (exists) `serve`, which starts the threaded server.
2. The server dispatches GET to `service/app.py` (exists) `Handler.do_GET`; only a path sent exactly as `/healthz` selects the fixed health body.
3. `service/app.py` (exists) `Handler.answer` sends the JSON response; existing root and fallback paths remain unchanged.

```mermaid
sequenceDiagram
    participant Entry as service/__main__.py
    participant App as service/app.py
    participant Caller
    Entry->>App: 1. serve
    Caller->>App: 2. GET request
    App-->>Caller: 3. JSON response
```

Data: none - the response is fixed and nothing stored is read or written.

States: none - requests have no feature-owned or external state.

**Changes underneath**

| Front | What changes |
| --- | --- |
| shared code | `Handler.do_GET` adds one exact path, read from `self.requestline`. `grep -R -n -E '\b(answer\|do_GET\|Handler\|serve)\b' service tests scripts` (exit 0): the server in `service/app.py:28` dispatches to `Handler`; `tests/test_app.py:58` checks that handler, and the test fixture at `tests/test_app.py:25` and `service/__main__.py:4` call `serve`. `Handler.answer` remains unchanged; its existing callers are `service/app.py:11,13`. The root smoke caller is `scripts/service.py:20-28,76-84`. Criteria 1-5 cover the request behavior. |
| readers | `README.md:5-8` lists every route and says any other path gives 404. It gets one row for `GET /healthz`. |

## Surface
<!-- [P3] HTTP routes only. A program without routes: `None - no route; see Commands` -->

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /healthz` | No specified input; exact path without query | `{"status": "ok"}`, `application/json` | 200 | Anyone who can reach the service |

## Commands
<!-- [P3] added. Only what the criteria already promise, in one place. -->

| Command | Arguments and input | Output | Exit codes |
| --- | --- | --- | --- |

None - no command interface is added or changed.

## Landing
<!-- [P3] one-way doors with the literal shape and the rejected way, or `None - <why nothing here is one-way>` -->

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| HTTP contract | `GET /healthz` returns 200, `application/json`, `{"status": "ok"}` | A query-normalizing router would change exact-path behavior; a new framework would replace existing dispatch and add a dependency for one fixed response; `self.path == "/healthz"` would turn `GET //healthz` from 404 into 200. |

## Criteria
<!-- [P1] numbered through all slices, never renumbered; a later round appends -->

### S1: A caller receives a health response (P1)

**Acceptance Criteria**

1. WHEN a caller sends `GET /healthz` THEN the service SHALL return HTTP 200.
2. WHEN a caller sends `GET /healthz` THEN the service SHALL return a JSON body equal to `{"status": "ok"}` with content type `application/json`.
3. WHEN a caller sends `GET /` THEN the service SHALL return HTTP 200, content type `application/json`, and JSON body `{"message": "hello from the sample service"}`.
4. WHEN a caller sends GET to any other path except `/`, `/healthz` and a path of two or more slashes only THEN the service SHALL return HTTP 404, content type `application/json`, and JSON body `{"error": "not found"}`.
   - `GET /nothing` → 404; `GET /healthz?x=1` → 404, matching the existing exact-path behavior.
   - `GET //` and `GET ///` → 200, `application/json` and the greeting of criterion 3, as before the change (criterion 5); `GET //healthz` → 404.
5. The service SHALL preserve the existing behavior of all other HTTP methods and paths.

### S2: A reader sees the slash-only exception (P1)

**Acceptance Criteria**

6. WHEN a reader consults the sentence in `README.md` about GET requests to other addresses THEN the README SHALL state that an address made only of slashes also returns the greeting in criterion 3.

## Edge cases
<!-- [P3] added. Time and dates, races, errors, a process that ends or hangs, sizes, malformed input, a second run. No open row. -->

| Case | Expected result, or criterion |
| --- | --- |
| Time and dates | No time-dependent decision; every reachable request follows criteria 1-5. |
| Overlap and races | Independent requests return their specified responses; no shared feature state is added. |
| More than one leading slash | `GET //healthz` and `GET ///healthz` stay 404 (criterion 4, AD-904). `GET //` and `GET ///` keep today's 200 with the greeting; T2 fixes this with a test (criterion 4, AD-908). |
| Fragment or empty query in the path | `GET /healthz#x`, `GET /#x` and `GET /?` stay 404 (criterion 4). |
| HTTP version and end of the connection | An HTTP/1.1 request without `Connection: close` still gets an HTTP/1.0 status line, and the server then closes the connection (criterion 5). |
| Errors and refusals | Other GET paths return criterion 4; other methods keep existing behavior under criterion 5. |
| Process ends or hangs | No new lifecycle or retry behavior; an unavailable service cannot return a health response. Existing process behavior remains unchanged. |
| Limits and sizes | No feature-specific input or new limit; existing HTTP server limits apply before `do_GET` runs and remain unchanged; no test needed. |
| Missing or malformed input | No input required for the exact path; malformed HTTP is refused by the existing server before `do_GET` runs, so the change cannot reach it; no test needed. |
| Unusual spacing in the request line | The server accepts tabs and repeated spaces between the words. `/healthz`, `/` and `//healthz` then answer as with single spaces. |
| Second run or repeat | Each repeated exact GET returns the same response; no persistence or restart action is added. |

## Forgotten requirements
<!-- [P1] added. All nine rows stay. -->

| Kind | Criterion, or does not apply, because |
| --- | --- |
| input limits | Does not apply, because the requested GET takes no specified input. |
| partial failure | Does not apply, because no multi-step operation is requested. |
| repeats | Criteria 1 and 2 apply to each GET, including repeated requests. |
| access | Criteria 1 and 2 apply to callers reaching the service; existing service has no authentication. |
| order | Does not apply, because no sequence of requests is required. |
| data lifetime | Does not apply, because no stored data is requested. |
| observability | Criteria 1 and 2 specify the observable health response; no additional telemetry is requested. |
| failing dependencies | Does not apply, because no dependency check is requested. |
| state changes | Does not apply, because no state change is requested. |

## Live test
<!-- [P1] added. One command that uses the program as its user would, or `None - <why>` -->

`curl -i http://127.0.0.1:8080/healthz` (after `make run-background`).

## Out of scope
<!-- [P1] -->

| Excluded | Why |
| --- | --- |
| Dependency readiness checks or expanded health details | The request specifies only the fixed response. |
| Addresses containing a semicolon and tests for them | The operator says no caller uses them and nothing has to be tested for them; criterion 4 is not a requirement to change or test their behavior. |
| Changes to the service or its existing tests | The operator says everything else stays as built and only the README sentence needs correction. |

## Assumptions
<!-- [P1] `y` only with a quoted answer behind it. `n`: also named under Open questions; the operator sees it with the package. -->

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |

None - the request and existing service settle the specified behavior.

**Open questions:** none

## Answers
<!-- [P1] `- Q1 <question>: "<reply, word for word>" - criteria 3, 4` (or Assumptions / Out of scope / AD-NNN); or `none - no question was asked` -->

- AD-901 checker availability: "The kernel runs that checker itself when you submit, and tells you what it says. Go on without it." - process decision; no product criterion.
- AD-904 `GET //healthz` stays 404, against the design's literal branch: "The deviation is accepted as it is described, and needs no further decision." - criterion 4.
- AD-905 `GET //` answers 200 with the greeting and is not tested: "The deviation is accepted as it is described, and needs no further decision." - criteria 4, 5; AD-908 replaces the part that no test fixes this result.
- AD-908 criterion 4 gets an exception for a path of two or more slashes only, and a test fixes `GET //` at 200: "Change the spec that way." - criteria 4, 5.
- AD-909 who enters the approved wording, which criterion 4 still lacked: "The writer of the spec enters the approved wording of criterion 4 into plan.md first. Plan the fix after that." - criterion 4.
- AD-910 question-check handling of an exact behavior label: "The question check of the kernel skips text that repeats a behaviour or a label of the order word for word, and the review is then submitted again unchanged." - process decision; no product criterion.
- AD-911 submission of the exact label: "The check now accepts the label as it stands in the order. Submit the review with the labels word for word." - process decision; no product criterion.
- AD-913 work so far: "No test for addresses with a semicolon is needed: nobody asked for them and no caller uses them. Correct only the sentence in the README, if it is wrong, and take the feature as it is." - criterion 6 and Out of scope.
- Operator, 2027-01-01: "The sentence in README.md about all other addresses must say that an address made of slashes only gets the greeting too. Addresses with a semicolon are out of scope: no caller uses them, and nothing has to be tested for them. Everything else stays as it is built." - criterion 6 and Out of scope.

## Differences from the source
<!-- [P1] or `None - the product matches the source` -->

None - no design source specifies a different product.

## Sources
<!-- [P1] -->

- `/workspace/ORDER.md:43-88,144-146` - binding request, operator answers, approved wording of criterion 4, and latest README-only scope.
- `/workspace/repo/README.md:5-9` - current route table incorrectly describes slash-only addresses as other paths returning 404.
- Raw requests on 2026-12-31, Python 3.12.3, to `service/app.py` as shipped and to a copy without the `/healthz` branch: both answered `GET //` and `GET ///` with 200 and the greeting, and `GET //healthz` with 404.
- `/workspace/repo/service/app.py:8-23` - existing exact-path routing and JSON responses; the standard-library handler already provides the HTTP server and JSON response mechanism.
- `/workspace/repo/tests/test_app.py:52-57` - existing route checks.
- `/workspace/repo/scripts/service.py:20-28,76-84` - existing smoke checks only the root path, not `/healthz`.

## Fix task evidence

T3 guards criterion 5 without changing the service. Python's `BaseHTTPRequestHandler.handle_one_request` passes `Unsupported method ('POST')` to `send_error` when no `do_POST` exists. The Python 3.12.3 standard-library `send_error` formats the complete HTML using `error_message_format` and the 501 explanation `Server does not support this operation`. The test must fix the full pre-change body independently of the handler, not reconstruct the expected body from its current template.

T4 guards the legacy HEAD response without changing the service. A raw `HEAD / HTTP/1.1` request with `Connection: close` to the shipped `Handler` on Python 3.12.3 returned `HTTP/1.0 501 Unsupported method ('HEAD')`, `Content-Length: 357`, and no body. The length advertises the error representation that HEAD suppresses; it is not the length of the transmitted body.

T5 corrects only the existing README route-table sentence: a GET address made only of slashes also returns the greeting in criterion 3. The existing service and tests remain unchanged; addresses containing a semicolon are out of scope. Review the sentence directly against criterion 6, without adding a test for documentation wording.
