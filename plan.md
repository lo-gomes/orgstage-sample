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
| a body stops the service from answering others | Each connection has its own thread (`ThreadingHTTPServer`, as today). One deadline for the whole body, 10 seconds after `do_POST` begins and set before the first read, ends the wait of that thread: every read is a single `recv` that may wait only for the time left, so no wait outlasts the deadline by more than the moment the thread needs to wake up, far less than the one second the operator allows (AD-905, see External behavior). The end of the connection or a reset ends the wait at once. Every way a body can be refused by the parser is caught and becomes the 400. | 10, 11, 12, 13 |
| anything from a body appears in an error answer | The three errors are fixed texts chosen by status alone; no code path hands the body or an exception's text to an answer. Only the 200 branch gets the body. | 9 |
| a 200 answer carries a key or value that differs from what was sent | The 200 answer is the received bytes themselves. The parser only says yes or no, and its result is thrown away, so nothing can be rounded, merged or re-encoded. A body that is not complete never reaches the parser. | 2, 7 |
| a body announced as longer than 4096 bytes is read | The service reads without a buffer (`Handler.rbufsize = 0`): `http.server` takes request line and headers from the socket and stops after the empty line, so no byte of a body has left the operating system when the length is judged. The 413 and the 411 branch contain no read. | 5 |
| an answer the service gives today changes | `do_POST` first compares the target as the client sent it (from `requestline`, not `self.path`) with `/echo`. Anything else gets the same `send_error` call that `http.server` makes today. `do_GET` and the protocol version stay as they are. Neither reading without a buffer nor the NUL for a lone CR in a header line changes an answer (see External behavior); the request line is not touched. | 14, 15 |
| anything from a body appears in the log | No log call gets the body. Errors of decoding and parsing, whose texts can hold parts of it, are caught where they arise and never reach the traceback that `socketserver` prints. The connection ends after each answer, so left-over body bytes are never taken for a request line, which would be logged. | 17 |

## External behavior
<!-- [P1] begins it with what it already tried, or leaves `None - P3` · [P3] completes and may change it. `assumed` blocks.
     What only the operator could answer: `doc`, evidence `operator, AD-004: "<their words>"`. -->

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| Python's `json.loads` takes more than JSON in UTF-8: `NaN`, `-Infinity`, UTF-16 bytes, and UTF-8 bytes with a byte order mark | sandbox | 2027-01-01, Python 3.12.3, each one parsed without an error |
| `json.loads` followed by `json.dumps` changes values: `1e400` becomes `Infinity`, `0.12345678901234567890123` becomes `0.12345678901234568`, `{"a": 1, "a": 2}` becomes `{"a": 2}` | sandbox | 2027-01-01, Python 3.12.3; the last one also in https://docs.python.org/3.12/library/json.html: "it ignores all but the last name-value pair for a given name" |
| Python's `int()` takes `+5` and `1_0`, and raises an error for `²`, although `"²".isdigit()` is true, and for more than 4300 digits, leading zeros included: 5000 zeros and a 2 raise it too | sandbox | 2027-01-01, Python 3.12.3. Prototype: a build that took this error for "too long" gave that length 413; with the zeros dropped first it got 200 |
| the header parser drops spaces and tabs before a value and keeps those behind it | sandbox | 2027-01-01, Python 3.12.3, prototype: `Content-Length:  2` with a space and a tab behind it got 411 until they were stripped, then 200 |
| 10 seconds counted from the start of `do_POST` are what criterion 12 asks for | doc | operator, AD-903: "Ten seconds counted from the start of do_POST are exact enough; the time the standard library needs to read the headers doesn't count." |
| the limit of 10 seconds needs an accuracy of one second, for the 400 and for a body that is still taken | doc | operator, AD-905: "The ten seconds need an accuracy of one second, no more: an answer that comes, or a body that is still taken, up to one second later is right. Nothing has to be planned or tested for differences below one second." |
| with the time left as the limit of each read, the planned loop ends within that second | sandbox | 2027-01-01, Python 3.12.3, prototype, 100 clients whose last byte was sent between 50 ms before and 50 ms after their 10 seconds, twice idle and twice while 50 clients sent 4.8 MB of headers each, again and again: the latest body taken was complete 15 ms after the deadline, the latest 400 was decided 19 ms after it, and none before it |
| `http.server` calls `do_POST` a moment after it has read the empty line: it parses the headers in between | sandbox | 2027-01-01, Python 3.12.3, `rbufsize = 0`, longest time between the two: 0.14 ms with 59 bytes of headers (20 runs), 19 ms with 6.4 MB, close to the most it takes (5 runs) |
| a deadline taken when `do_POST` begins does not depend on when the first piece comes or how long the headers took | sandbox | 2027-01-01, prototype, 400 after 10.0 seconds for each of: first piece after 8 seconds, no piece at all, headers that ended 6 seconds after the request line. A limit started at the first piece gave 18.0 seconds and no answer within 25; one started at the request line or the connection gave 4.0 |
| `http.server` closes the connection after each answer as long as it speaks HTTP/1.0, which the service does today | sandbox | 2027-01-01, `GET` and `POST` to the service of the repository, each connection ended after the answer |
| when the service answers without reading the body, a client that has sent up to 100,000 body bytes still gets the answer; one that is still sending 5,000,000 bytes gets a broken pipe | sandbox | 2027-01-01, throwaway handler on loopback, 20 tries for each size: 0 answers lost, and 20 of 20 |
| a time limit set on a Python socket counts for each read anew, not for the whole body | sandbox | 2027-01-01, Python 3.12.3, throwaway handler with a limit of 2 seconds: 8 bytes sent one per second still got 200 after 7 seconds; with one limit for the whole body the same client got 400 after 2 seconds |
| an error that nobody catches in a handler is written to the log with its text, and that text can hold parts of the body | sandbox | 2027-01-01, Python 3.12.3: the byte FF in a body left `can't decode byte 0xff in position 7` in the log, a `KeyError` left the whole body |
| `http.server` lets 5 connections queue; when 50 clients connect in the same instant, one is now and then reset before it gets any answer | sandbox | 2027-01-01, `request_queue_size = 5` in Python's `socketserver.py:444`; throwaway handler: 1 of 300 clients reset, and 0 of 300 with 0.02 seconds between them |
| `http.server` makes `/echo` of `//echo` in `self.path`, while `requestline` keeps what was sent | sandbox | 2027-01-01, `parse_request` in Python 3.12.3 read; prototype: with `self.path`, `POST //echo` got another answer than today's 501 |
| for a method it does not know, `http.server` answers with `send_error(501, "Unsupported method (%r)" % self.command)` | sandbox | 2027-01-01, `handle_one_request` in Python 3.12.3 read; prototype: the same call in `do_POST` gave the same bytes but for `Date`, for 7 targets |
| the header parser stops at a line that is not a header field (`junk`, or `Transfer-Encoding : chunked` with a space before the colon), hides what follows, and notes a `MissingHeaderBodySeparatorDefect` in `headers.defects`; multipart types leave other defects there | sandbox | 2027-01-01, `http.client.parse_headers`, Python 3.12.3 |
| the header parser also ends a line at a CR without LF, `http.server` only at an LF. So a lone CR cuts a field in two, hides the fields behind it, or ends the headers with no defect noted (`X: a` or nothing, then CR CR LF) | sandbox | 2027-01-01, Python 3.12.3, `_read_headers` in `http/client.py` and `_parsegen` in `email/feedparser.py` read. Prototype without the NUL, body `{}`: `Content-Length: 2`, CR, `:y` got 200; `User-Agent: a`, CR, `b` before the length got 411; `X: a`, CR CR LF, `Transfer-Encoding: chunked` behind the length got 200 |
| with each lone CR made a NUL, no field is cut or hidden without a `MissingHeaderBodySeparatorDefect` | sandbox | 2027-01-01, Python 3.12.3, same prototype with the NUL: 27 sets of headers, the three above among them, all got the expected 200 or 411, `Content-Type: message/rfc822` and `multipart/form-data` too; 13 of them failed without it. A NUL is neither a digit nor allowed in a field name, so a CR in the length, or in or before a name, ends in 411 |
| the NUL for a lone CR changes no answer of today | sandbox | 2027-01-01, service of the repository against the prototype, each in its own process, 1054 requests: `GET`, `PUT`, `HEAD`, `BREW`, other `POST` and malformed request lines, with 17 sets of headers (lone CRs, `Connection`, `Expect`, lines just below and above 65,536 bytes, 98 to 101 fields). The same bytes but for `Date`, 1054 of 1054 |
| a `Transfer-Encoding` field with an empty value is in `headers`, but its value is `''`, which counts as false | sandbox | 2027-01-01, Python 3.12.3, prototype, with `Content-Length: 2` and `{}`: a build that asked whether the field is there gave 411, one that asked for its value gave 200 |
| `http.server` reads through a buffer by default and so takes the start of a body, up to 8192 bytes, from the socket together with the headers; with `rbufsize = 0` it takes nothing behind the empty line | sandbox | 2027-01-01, `StreamRequestHandler.setup` in `socketserver.py` and `makefile` in `socket.py`, v3.12.3, read: 0 gives the raw `SocketIO`. Prototype on a socket pair, 4097 and 100,000 body bytes sent with the headers: after the 413 every one of them could still be read from the socket; with the buffer back the same test failed |
| one `read(n)` of the raw `SocketIO` is one `recv`; one `read(n)` of the buffered reader is as many as it needs, each with the full time limit | sandbox | 2027-01-01, `SocketIO.readinto`, v3.12.3, read. Prototype, one byte every 2 seconds: 400 after 10 seconds without the buffer, 200 with it |
| reading without a buffer changes no answer of today and no end of a connection | sandbox | 2027-01-01, service of the repository against the prototype, both with 128 requests, 20 times each: `GET`, `PUT`, `HEAD`, `POST` and `BREW` with 0 to 100,000 body bytes, and malformed or oversized request lines and headers. The same bytes but for `Date`, and a normal end, 2560 of 2560 on each side |
| reading without a buffer costs one system call for each byte of the headers | sandbox | 2027-01-01, processor time of client and service together, before and after: `GET` with short headers 0.30 and 0.35 ms, with 1 kB of headers 0.29 and 0.91 ms, with 5 MB of headers 16 ms and 3.3 s. While 50 clients sent 5 MB of headers without a break, `GET /` of another client took 2 and 11 ms in the middle, 13 ms and 1.0 s at worst |
| `json.loads` with `parse_constant` raising, and numbers left as text, takes 2045 nested arrays in a thread and refuses every example of criterion 6 once the bytes were decoded as strict UTF-8 | sandbox | 2027-01-01, Python 3.12.3; about 0.3 ms for the two worst bodies together |
| a service that speaks HTTP/1.0 sends no `100 Continue`, and answers as soon as the body is there | sandbox | 2027-01-01, prototype: `Expect: 100-continue` with the body sent at once got 200 |
| when the service closes with body bytes unread, the client still gets the whole answer and then the end of the connection | sandbox | 2027-01-01, prototype without a buffer, 413 with 0, 9, 4097, 20,000, 100,000 and 5,000,000 body bytes, sent with the headers and right after them, 80 tries each: 960 whole answers and 960 normal ends. With 5,000,000 bytes the client's sending broke off each time. A reset after the answer was not seen here, but these tries do not rule it out |
| when a client has closed the connection while the service waits, the answer to it can fail, which `socketserver` writes to the log as a traceback | sandbox | 2027-01-01, prototype, half a body and then a close: a traceback with source lines and the client's address, nothing of the body |

## Existing tools
<!-- [P3] added. Open source first, then paid. The spec writer names what it found under Sources. -->

| Tool | Tried or read | Licence | Used, or why not |
| --- | --- | --- | --- |
| Python's `http.server` and `json` (3.12.3) | run on 2027-01-01, see External behavior | PSF-2.0 | Used: the service already stands on the first, and the second does all the parsing. Nothing is parsed by our own code but the digits of one header. Its header parser also ends a line at a lone CR, which `http.server` does not and no option turns off, so one byte is replaced in the lines before it gets them (see Landing). |
| orjson 3.13.0 | run on 2027-01-01 | MPL-2.0 AND (Apache-2.0 OR MIT) | Not used: the request allows the standard library only. It also refuses `1e400`, `"\ud800"` and more than about 1000 nested arrays, which must get 200. |
| httpbin | `core.py` and LICENSE read on 2027-01-01 | ISC | Not used: it needs Flask and wraps the object with headers and address. |
| mendhak/http-https-echo | README and `package.json` read on 2027-01-01 | its page says MIT, its `package.json` BSD-3-Clause | Not used: a separate Node service in Docker. |
| Paid services | not searched | - | Not used: the request adds a route to this service with the standard library only, so no other service can do it. |

## Shape
<!-- [P3] numbered path with (exists)/(new) · `sequenceDiagram` or `flowchart` with the same names · `erDiagram` with a `New:` line,
     or `Data: none - <why>` · states, or `States: none - <why>` · **Changes underneath** with the row `shared code` naming every caller -->

It reuses the service's `Handler`, its `answer` and the standard library's JSON parser. All rules run in
`service/app.py`, which the tests reach over a real connection.

1. a `POST` -> `http.server` (exists) - reads and parses request line and headers up to the empty line and nothing behind it (`Handler.rbufsize = 0`, new), calls `Handler.do_POST`. On their way to the parser, every CR in a header line that is not part of the CR LF at its end becomes a NUL (`Handler.parse_request`, new), so the parser sees the same lines that `http.server` read
2. `Handler.do_POST` (new) - target as sent is not `/echo`: today's 501; otherwise it goes on
3. `Handler` (exists) - sets the deadline, then judges the length from the headers alone: a `Transfer-Encoding` field, a `MissingHeaderBodySeparatorDefect` or no usable length -> 411, above 4096 -> 413; leading zeros are dropped and more than four digits left are above 4096, so no long text is turned into a number
4. `Handler` (exists) - reads exactly the announced number of bytes, one `recv` at a time, each with the time that is left until the deadline, 10 seconds after `do_POST` began; ended, or bytes missing and no time left -> 400 without another read
5. `json` (exists) - says whether the bytes are one JSON object in UTF-8; if not -> 400
6. out: 200 with the very bytes that came in; `http.server` closes the connection after this and every other answer

```mermaid
sequenceDiagram
    participant C as Client
    participant S as http.server
    participant H as Handler
    participant J as json
    C->>S: 1. POST, headers
    Note over S,H: 1. a lone CR in a header line becomes a NUL
    S->>H: 2. do_POST
    H-->>C: 2. not /echo: 501 as today
    H-->>C: 3. no usable length: 411, above 4096: 413
    C->>H: 4. body, at most 10 seconds
    H-->>C: 4. ended early or late: 400
    H->>J: 5. the bytes, decoded as UTF-8
    J-->>H: 5. an object, or not
    H-->>C: 5. not an object: 400
    H-->>C: 6. 200, the same bytes
    S-->>C: 6. end of the connection
```

Data: none - nothing is stored.

States of one `POST /echo`; the client, which is outside, triggers all but the deadline:

```mermaid
stateDiagram-v2
    [*] --> Judged : headers complete
    Judged --> Closed : 411 or 413
    Judged --> Waiting : length from 0 to 4096
    Waiting --> Waiting : a piece arrives, same deadline
    Waiting --> Checked : all bytes are there
    Waiting --> Closed : client ends its sending, 400
    Waiting --> Closed : 10 seconds are over, 400
    Waiting --> Closed : client resets, no answer
    Checked --> Closed : 200 or 400
    Closed --> [*] : the thread ends
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | `POST` to `/echo` was an unknown method, now it is a route; every other `POST` still gets the 501 |
| stored data | nothing to migrate |
| readers | `README.md` lists the calls and gets the new one |
| shared code | `Handler.answer(status, body)` may be split so that ready bytes can be sent too; what it sends stays the same - callers (`grep -rn "answer(" service scripts tests`): `service/app.py:11` and `:13`, both in `do_GET` (criterion 15); the function `answers()` in `scripts/service.py` is another one. `Handler` itself is used by `serve` and by `tests/test_app.py:58`. `rbufsize = 0` is for every request, so also for `do_GET` and for the errors `http.server` sends by itself: their answers stay the same (criteria 14 and 15). `parse_request` is called by `http.server` alone (`handle_one_request`), also for every request; the override changes only what the header parser reads, and puts `self.rfile` back also when the parser raises |

## Surface
<!-- [P3] HTTP routes only. A program without routes: `None - no route; see Commands` -->

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `POST /echo` | `Content-Length` of 0 to 4096, and a body of that length: one JSON object in UTF-8 | the same object, or `{"error": "…"}` with one of three fixed texts; always `application/json` | `200`, `400`, `411`, `413` | anyone who reaches the service |

## Commands
<!-- [P3] added. Only what the criteria already promise, in one place. -->

None - no command is added or changed; `make run-background`, `make smoke` and `make stop` stay as they are.

## Landing
<!-- [P3] one-way doors with the literal shape and the rejected way, or `None - <why nothing here is one-way>` -->

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| what a 200 answer holds | the bytes of the request's body, unchanged, white space included | Parse and write anew: loses repeated keys, long decimals and `1e400`. Parse into pairs and `Decimal` and write with an encoder of our own: meets the criteria, but it is code we would have to get right, for the same result. |
| how a body stays unread until its length is judged | `rbufsize = 0` in `Handler`, for all requests; the body is then read from `self.rfile`, which is the raw socket stream | Keep the buffer: it takes the start of every body before `do_POST` runs. Choose the reader after the request line, buffered for all but `POST /echo`: it works and spares other requests the reading byte by byte, but our own code would have to judge the request line before `http.server` parses it, and large headers sent to `/echo` would cost the same. Look ahead with `MSG_PEEK`: fewer calls, but it copies the body into the service and needs a reader of our own. |
| how a header line with a lone CR reaches the parser | `Handler.parse_request` calls the one of `http.server` while `self.rfile` is a small object whose `readline(limit)` takes the line from the real stream, keeps its length and the CR LF or LF at its end, and makes every other CR a NUL | Ask `headers.defects` or the payload afterwards: the first misses CR CR LF, and neither brings back a length hidden behind `User-Agent: a`, CR, `b`. Answer 411 to every lone CR: simpler, but refuses a length that is usable (criteria 1 and 4). A space instead of the NUL: takes a length with a CR behind its digits as usable. Read the header lines with a parser of our own: more code to get right, for the same result. |
| how the wait for a body ends | one deadline on the monotonic clock, 10 seconds after `do_POST` begins, whenever the first piece comes. `do_POST` begins once the headers have ended and `http.server` has parsed them, which took at most 19 ms when measured, so the 400 comes within the 10 to 15 seconds of criterion 12; the operator calls this start exact enough (AD-903, quoted under External behavior). In a loop, the socket's limit is set to what is left, then one unbuffered read, a single `recv`, takes what is there; afterwards the limit goes back to what it was | One `read` of a buffered reader for the whole body: the limit starts again with each piece. `Handler.timeout = 10`: counts anew for each read and would also limit the headers and every `GET`. A timer thread for each request that closes the socket: a second thread for each waiting client, and a race with the answer. Take the time when the empty line is read: needs a reader of our own around the socket stream, to gain at most 19 ms, which the operator does not ask for. |

- Nothing else in this change is hard to reverse. Names and the split into functions are the builder's.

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
| the system clock is set while a client waits | no effect: the deadline uses the monotonic clock |
| the last byte arrives close to the deadline, or up to one second after it | 200 or the 400 of criterion 12, never anything else. Both are right (operator, AD-905), so the clock is not read again once the body is complete, and no test looks at it. The answer itself is sent without the rest of that limit |
| many clients wait at once | criteria 11 and 12; each has its own thread and its own deadline, they share nothing |
| a client drips bytes | criterion 12: the 400 after 10 seconds, counted once |
| a client sends the first piece late, or none at all | criterion 12: the 400 after 10 seconds, counted from the start of `do_POST` and not from the first piece |
| a client takes long to send its headers, or `http.server` to read them | that time does not count: the body still has its 10 seconds (AD-903) |
| a body of 4097 bytes or more arrives together with the headers | criterion 5: 413, and all of it is still unread in the socket when the handler is done |
| a client resets while the service waits | criterion 13: no answer, the thread ends, nothing from the body in the log |
| a client leaves while an answer is being sent | as for `GET` today: a traceback without any of the body may reach the log, the service goes on |
| the service is stopped while clients wait | as today: waiting threads do not hold it up, the connections end |
| length 0; 4096; 4097; 5000 times the digit 9 | 400; read; 413; 413 (criteria 4 to 6) |
| a length behind leading zeros, 5000 of them too | the zeros do not count: with 2 behind them the two bytes are read, with 4097 behind them 413, with nothing behind them it is 0 and gets 400 |
| spaces or tabs around the length | they do not count (criterion 4) |
| the bytes ED A0 80, a surrogate written out, in a string | 400: strict UTF-8 does not have them; the escape `\ud800` gets 200 |
| a header line longer than 65,536 bytes, or 100 header fields or more (99 are still taken) | as today: 431 from `http.server`, before the service's own code runs |
| megabytes of headers within those limits | answered as today, with more processor time than today (see External behavior); others are still answered meanwhile |
| a request line that ends in `HTTP/0.9` | out of scope, operator, AD-903: "Requests in HTTP/0.9 are out of scope: nothing has to be planned or tested for them." Nothing is built or tested for it |
| `POST /echo` without a protocol version, or with an unknown one | as today: the error of `http.server`, before the service's own code runs |
| a line among the headers that is not a header field, such as `Transfer-Encoding : chunked` | 411: the parser hides what follows it, so no length can be trusted |
| a CR without LF in the value of another field, such as `User-Agent: a`, CR, `b` | it spoils only that field: with a usable length 200 |
| a CR without LF in the length, or `X: a`, CR, `Content-Length: 2` | 411: the CR is part of the value it stands in, so the length is not digits, or there is none |
| a header line that ends in CR CR LF, with `Transfer-Encoding` or a second `Content-Length` behind it | 411: the field behind it is seen |
| a line of only CR CR LF, or a CR in or before a field name | 411: not a header field. The same mechanism as the two rows above, so it has no test of its own (AD-907) |
| a `Transfer-Encoding` field with nothing, or only spaces, behind the colon | 411: the field is there, whatever its value (criterion 4) |
| `Transfer-Encoding` together with a length of 5000 | 411, because the length is not usable (criterion 4) |
| `POST //echo`, `POST http://host/echo` | 501 as today: not exactly `/echo` (criterion 14) |
| `GET`, `PUT` or `HEAD` of `/echo` | as today (criterion 15) |
| 2045 nested arrays; a number of 4089 digits | 200 (criteria 1 and 2) |
| bytes beyond the announced length | never looked at: only the announced bytes are judged, and the connection ends after the answer |
| `Expect: 100-continue` | no `100` is sent, as today; a client that waits for one sends its body after a moment of its own, and has the 10 seconds |
| `Connection: keep-alive` | the connection ends all the same, as today |
| the same request a second time | the same answer; nothing is kept |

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
