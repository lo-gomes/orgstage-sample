# Sample service

A tiny HTTP service on port 8080 that only uses Python's standard library. It exists to try changes on.

| Call | Answer |
|---|---|
| `GET /` | 200, `{"message": "hello from the sample service"}` |
| `GET` of any other path | 404, `{"error": "not found"}` |
| `POST /echo` with a JSON object of at most 4096 bytes | 200, the same object; 400, 411 or 413 with `{"error": "…"}` otherwise |

`make install` · `make test` (writes `build/junit.xml`) · `make lint` · `make run-background` · `make smoke` · `make stop`
