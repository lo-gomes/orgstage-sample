# Sample service

A tiny HTTP service on port 8080 that only uses Python's standard library. It exists to try changes on.

| Call | Answer |
|---|---|
| `GET /` | 200, `{"message": "hello from the sample service"}` |
| `GET /healthz` | 200, `{"status": "ok"}` |
| `GET` of any other path | 404, `{"error": "not found"}`, except an address made only of slashes, such as `//` or `///`, which also returns the greeting |

`make install` · `make test` (writes `build/junit.xml`) · `make lint` · `make run-background` · `make smoke` · `make stop`
