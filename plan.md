<!-- plan.md of one feature. Sections and order are those of tlc-spec-lean 3.4.0; "added" ones belong to this factory.
     [P1] spec writer, frozen by the operator's approval · [P3] planner. Keep every heading, also when the answer is `None - <why>`.
     Nobody writes the lines Approved, Settled, Break the plan, Review or Fix pass: the kernel keeps them in the ledger. -->
# Echo a small JSON object

## Problem
<!-- [P1] What is true today, who pays, what it costs. Then: what is different when this ships. No solution. -->

The service answers only `GET`. Every `POST` gets 501 and an HTML page (run on 2027-01-01), so a client cannot send it
JSON and see what arrived. Whoever calls the service pays for that. The request gives no evidence of how often it
happens or what it costs.

When this ships, a client that sends a JSON object of at most 4096 bytes to `POST /echo` gets the same object back. A
client that sends anything else gets a short, fixed error. Everybody else is served as before.

## Must never
<!-- [P1] harm and criterion · [P3] only the column Mechanism; until then it holds `P3` -->

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| a body stops the service from answering others | P3 | 10, 11, 12, 13 |
| anything from a body appears in an error answer | P3 | 9 |
| a 200 answer carries a key or value that differs from what was sent | P3 | 2, 7 |
| a body announced as longer than 4096 bytes is read | P3 | 5 |
| an answer the service gives today changes | P3 | 14, 15 |
| anything from a body appears in the log | P3 | 17 |

## External behavior
<!-- [P1] begins it with what it already tried, or leaves `None - P3` · [P3] completes and may change it. `assumed` blocks.
     What only the operator could answer: `doc`, evidence `operator, AD-004: "<their words>"`. -->

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| Python's `json.loads` takes more than JSON in UTF-8: `NaN`, `-Infinity`, UTF-16 bytes, and UTF-8 bytes with a byte order mark | sandbox | 2027-01-01, Python 3.12.3, each one parsed without an error |
| `json.loads` followed by `json.dumps` changes values: `1e400` becomes `Infinity`, `0.12345678901234567890123` becomes `0.12345678901234568`, `{"a": 1, "a": 2}` becomes `{"a": 2}` | sandbox | 2027-01-01, Python 3.12.3; the last one also in https://docs.python.org/3.12/library/json.html: "it ignores all but the last name-value pair for a given name" |
| Python's `int()` takes `+5` and `1_0`, and raises an error for 5000 digits and for `²`, although `"²".isdigit()` is true | sandbox | 2027-01-01, Python 3.12.3 |
| `http.server` closes the connection after each answer as long as it speaks HTTP/1.0, which the service does today | sandbox | 2027-01-01, `GET` and `POST` to the service of the repository, each connection ended after the answer |
| when the service answers without reading the body, a client that has sent up to 100,000 body bytes still gets the answer; one that is still sending 5,000,000 bytes gets a broken pipe | sandbox | 2027-01-01, throwaway handler on loopback, 20 tries for each size: 0 answers lost, and 20 of 20 |
| a time limit set on a Python socket counts for each read anew, not for the whole body | sandbox | 2027-01-01, Python 3.12.3, throwaway handler with a limit of 2 seconds: 8 bytes sent one per second still got 200 after 7 seconds; with one limit for the whole body the same client got 400 after 2 seconds |
| an error that nobody catches in a handler is written to the log with its text, and that text can hold parts of the body | sandbox | 2027-01-01, Python 3.12.3: the byte FF in a body left `can't decode byte 0xff in position 7` in the log, a `KeyError` left the whole body |
| `http.server` lets 5 connections queue; when 50 clients connect in the same instant, one is now and then reset before it gets any answer | sandbox | 2027-01-01, `request_queue_size = 5` in Python's `socketserver.py:444`; throwaway handler: 1 of 300 clients reset, and 0 of 300 with 0.02 seconds between them |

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

"Error answer" means the answers of criteria 4 to 7 and 12.

### S1: a client gets its JSON object back (P1)

**Acceptance Criteria**

1. WHEN a client sends `POST /echo` with a usable `Content-Length` of at most 4096 and a body of that length that is one JSON object in UTF-8 THEN the system SHALL answer 200 with `Content-Type: application/json` and one JSON object in UTF-8 as the body
   - `{}` → 200; an object of exactly 4096 bytes → 200; 2045 arrays nested in `{"a":…}`, 4096 bytes → 200
   - no `Content-Type` in the request, or `text/plain` → 200, because only the body decides
2. The object in a 200 answer SHALL hold, at every depth, the same keys with the same values as the object that was sent: strings equal character by character, numbers equal as exact decimal numbers, arrays in the same order, and every pair as often as it was sent
   - `{"a": 0.12345678901234567890123}` → the same number, not rounded; `{"a": 1e400}` → `1e400`, not `Infinity`
   - `{"a": 1, "a": 2}` → both pairs, the 1 before the 2; `{"a": "\ud800"}` → the same string
   - white space, the way a character is escaped, and the order of different keys may differ
3. WHEN the body of an allowed length arrives in several pieces within the 10 seconds of criterion 12 THEN the system SHALL answer as if it had arrived in one
   - `{"a"`, a pause of 1 second, `: 1}` → 200 with `{"a": 1}`; the same with a pause of 8 seconds

### S2: a client that sends anything else gets a fixed error (P1)

**Acceptance Criteria**

4. IF a `POST /echo` has no usable `Content-Length` THEN the system SHALL answer 411 with `Content-Type: application/json` and `{"error": "a length is needed"}`, without waiting for a body. Usable means: exactly one `Content-Length` field, its value without surrounding spaces is one or more of the digits 0 to 9, and there is no `Transfer-Encoding` field
   - no field; an empty value; `-1`; `+2`; `1_0`; `2.0`; `abc`; the byte B2 (`²`); `2, 2`; the field twice → 411
   - `Transfer-Encoding: chunked`, with or without `Content-Length: 2` → 411
   - `0002` with the body `{}` → 200
5. IF a `POST /echo` has a usable `Content-Length` above 4096 THEN the system SHALL answer 413 with `Content-Type: application/json` and `{"error": "too long"}`, without reading the body
   - `4097`, and the client sends the headers and not one byte of the body → the whole answer arrives within 5 seconds
   - 5000 times the digit 9 → 413; `4096` → not 413
6. IF a body of an allowed length is not exactly one JSON object in UTF-8 THEN the system SHALL answer 400 with `Content-Type: application/json` and `{"error": "a JSON object is needed"}`
   - `Content-Length: 0`; `[1]`; `"a"`; `null`; `{"a": 1`; `{}{}` → 400
   - `{"a": NaN}`, `{"a": Infinity}`, `{"a": -Infinity}` → 400, because JSON has no such values
   - the byte FF inside a string; `{"a": 1}` in UTF-16; `{"a": 1}` behind a UTF-8 byte order mark → 400
7. IF a client ends its sending before the announced number of bytes has arrived, and still listens, THEN the system SHALL answer 400 as in criterion 6, also when the part that arrived is a JSON object by itself
   - `Content-Length: 100`, then `{"a": 1}`, then the client closes its sending side → 400
8. WHEN the system has sent an error answer THEN it SHALL close the connection
   - the client keeps its side open → it reads the end of the connection within 5 seconds after the answer
9. An error answer SHALL hold nothing from the body, in its status line, its headers or its content
   - `{"q7Zx-key": "q7Zx-value"` → 400, and `q7Zx` is nowhere in the raw answer; the same with that text sent as the body of a 411 and of a 413, and as the half that arrived before a 400 of criterion 12

### S3: everybody else is served as before (P1)

**Acceptance Criteria**

10. WHEN the system has sent an error answer THEN it SHALL answer the next `GET /` of another client with 200 and `{"message": "hello from the sample service"}`, and the next valid `POST /echo` with 200
    - once after each of 400, 411 and 413, and once after the 400 of criterion 12
11. WHILE 50 clients, connected one after another, have each announced 8 bytes, sent 4 and kept the connection open, WHEN another client sends `GET /` the system SHALL answer it with 200 within 5 seconds
12. IF a client keeps the connection open and a body of an allowed length has not arrived completely 10 seconds after the end of the request's headers THEN the system SHALL stop waiting and answer 400 as in criterion 6. It is one limit for the whole body, and a piece that arrives does not start it again
    - `Content-Length: 8`, then `{"a"`, then nothing → the 400 arrives no sooner than 10 and no later than 15 seconds after the headers were sent
    - `{"a": 1}`, one byte every 2 seconds → the same 400 in the same time, not 200
    - `Content-Length: 100`, then `{"a": 1}`, then nothing → the same 400, although the part that arrived is a JSON object
    - 50 such clients, connected one after another → each gets its 400, and no thread that waited for them is left 15 seconds after the last one sent its headers
13. IF a client leaves before it has sent the announced body THEN the system SHALL end its wait for that client within 5 seconds and go on answering others
    - the client closes the connection, or resets it → the thread that waited has ended, and `GET /` → 200
14. WHEN a client sends `POST` to anything but exactly `/echo` THEN the system SHALL answer as it does today: 501, `Content-Type: text/html;charset=utf-8`, the status text and the page with `Unsupported method ('POST')`; only the `Date` header may differ
    - `/`; `/nothing`; `/echo/`; `/echo?a=1`; `/nothing` without a `Content-Length` → 501
15. WHEN a client sends a method other than `POST` to any path THEN the system SHALL answer as it does today; only the `Date` header may differ
    - `GET /` → 200 with the greeting; `GET /nothing` and `GET /echo` → 404 with `{"error": "not found"}`; `PUT /echo` → 501
16. The service SHALL import nothing but its own package and Python's standard library

### S4: what strangers send stays out of the log (P1)

**Acceptance Criteria**

17. The log SHALL hold nothing from the body of a `POST /echo`, whatever the answer is and also when there is none. The log is all that the service writes to its standard output and its standard error; `make run-background` puts both into `build/service.log`
    - a body with `q7Zx` in a key and in a value, once for each of: 200; 400 for a body that is not a JSON object; 400 for a body cut short; 400 of criterion 12; 411; 413; a client that resets the connection after half the body → `q7Zx` is nowhere in the log
    - `{"q7Zx": "` followed by the byte FF and `"}` → 400, and neither `q7Zx` nor `0xff` is in the log

## Edge cases
<!-- [P3] added. Time and dates, races, errors, a process that ends or hangs, sizes, malformed input, a second run. No open row. -->

| Case | Expected result, or criterion |
| --- | --- |

## Forgotten requirements
<!-- [P1] added. All nine rows stay. -->

| Kind | Criterion, or does not apply, because |
| --- | --- |
| input limits | Criteria 4, 5 and 6: a usable length, at most 4096 bytes, one JSON object in UTF-8. Criterion 1 holds the allowed side of the limit. |
| partial failure | Criteria 3, 7, 12 and 13: a body in pieces, a body cut short, a body that is not complete after 10 seconds, a client that leaves. |
| repeats | does not apply, because nothing is kept between requests: the same request gets the same answer. A key repeated inside one object is in criterion 2. |
| access | does not apply, because the request opens `POST /echo` to strangers and the service has no login today. It goes on listening on 127.0.0.1 only. |
| order | Criterion 2 for the order inside the object, criteria 4 and 5 for the length being judged before any body. Requests do not depend on each other. |
| data lifetime | Criterion 17: nothing from a body stays behind in the log. The request asks for nothing to be stored. |
| observability | Criterion 17 for what the log must not hold, so a refused body cannot be looked up there. Nobody asked for more than today's line with address, request line and status. |
| failing dependencies | does not apply, because the service calls no other system and uses the standard library only (criterion 16). |
| state changes | does not apply, because the service holds no state that a request could change. That one request leaves the next ones unharmed is criterion 10. |

## Live test
<!-- [P1] added. One command that uses the program as its user would, or `None - <why>` -->

```bash
make run-background && curl -sS --fail -i --data-binary '{"a": 1, "b": [true, null, "é"]}' http://127.0.0.1:8080/echo
```

Expected: exit code 0, status 200, `Content-Type: application/json`, and an object equal to the one sent. Today it ends
with exit code 22 and status 501 (run on 2027-01-01). `make stop` ends the service afterwards.

## Out of scope
<!-- [P1] -->

| Excluded | Why |
| --- | --- |
| A time limit for a connection that sends no request, or does not finish its headers | It holds a thread today too. The question of AD-901 said that this stays as it is, and the answer limits only a half-sent body. |
| A limit on how many clients may wait at once | Nobody asked for one. The 10 seconds of criterion 12 limit how long each one waits. |
| Getting the 413 or 411 to a client that goes on sending a large body | The body is not read and the connection is closed, as the request says. Such a client can see a broken connection before it reads the answer (see External behavior). |
| Reading bodies sent with `Transfer-Encoding: chunked` | The request ties the limit to `Content-Length` and refuses what has no usable one. |

## Assumptions
<!-- [P1] `y` only with a quoted answer behind it. `n`: also named under Open questions; the operator sees it with the package. -->

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| `POST /echo` with a query, such as `/echo?a=1` | It counts as another path and gets today's 501 (criterion 14). | The service compares the whole path today: `GET /?a=1` gets 404. | n |
| A UTF-8 byte order mark before the object | It gets 400 (criterion 6). | The mark is not part of JSON. The Python documentation says that the RFC prohibits adding it and lets a reader choose whether to ignore it. | n |
| The same key twice in one object | It gets 200 with both pairs (criterion 2). | It is still a JSON object, and dropping a pair would break "the same keys and values". | n |
| From when the 10 seconds run, and for what | From the end of the request's headers, once for the whole body (criterion 12). | The question of AD-901 spoke of "a client that needs more than 10 seconds for at most 4096 bytes". A limit for each piece would let a client that sends a byte now and then hold a thread for hours. | n |

**Open questions:** open, none of them blocks: the four rows marked `n` above (a query behind `/echo`, a byte order mark, the same key twice, from when the 10 seconds run). The defaults hold unless the operator changes them.

## Answers
<!-- [P1] `- Q1 <question>: "<reply, word for word>" - criteria 3, 4` (or Assumptions / Out of scope / AD-NNN); or `none - no question was asked` -->

- Q1 (AD-901) What should POST /echo do when a client announces a body of allowed length and then doesn't send all of it, but keeps the connection open?: "a half-sent body (Q1): b, a limit of 10 seconds and then the error that the request already defines." - criteria 3, 8, 11, 12
- Q2 (AD-902) What must never happen with POST /echo?: "What must never happen (Q2): a, your proposed list, with the log." - criteria 2, 5, 7, 9, 10, 11, 12, 13, 14, 15, 17

Both are from the operator's correction of 2027-01-01, which begins: "My two answers were swapped by mistake. They are:". It
replaces the answers first recorded under AD-901 (no time limit) and AD-902 (the log left open); those no longer hold.
The error in Q1 is the 400, because the length was usable and allowed, so the 411 and the 413 do not fit.

## Differences from the source
<!-- [P1] or `None - the product matches the source` -->

None - the product matches the source

## Sources
<!-- [P1] -->

- The operator's request "Echo a small JSON object" (F-001) - binding - route, answers, limit, errors, standard library only
- The operator's answers AD-901 and AD-902, as corrected by the operator on 2027-01-01 - binding - the limit of 10 seconds for a half-sent body, what must never happen, the log
- `service/app.py:8-24` in the repository - what the service answers and logs today
- https://docs.python.org/3.12/library/http.server.html and https://docs.python.org/3.12/library/json.html - read on 2027-01-01 - how the standard library treats connections, repeated keys, `NaN` and the byte order mark
- https://docs.python.org/3.12/library/socket.html - read on 2027-01-01 - `settimeout` limits each socket operation
- Existing tool: httpbin, https://github.com/postmanlabs/httpbin - `httpbin/core.py` read on 2027-01-01 - `POST /post` wraps the JSON in an object with headers and address, and it needs Flask, so it does not do this job
- Existing tool: mendhak/http-https-echo, https://github.com/mendhak/docker-http-https-echo - README read on 2027-01-01 - returns only the body with `response_body_only=true`, but it is a separate Docker service, and its README names no refusal of bodies that are not JSON objects
