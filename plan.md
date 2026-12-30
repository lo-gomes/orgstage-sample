# Health endpoint

## Problem
Nobody can see from outside whether the service runs. After this, one request answers it. (Reworked.)

## Must never
| Must never | Mechanism | Criterion |
| --- | --- | --- |
| the greeting changes | the route for the greeting is not touched | 2 |

## External behavior
None - only the standard library

## Existing tools
None - the standard library does it in three lines

## Shape
1. `service/app.py` (exists)

```mermaid
sequenceDiagram
    caller->>app: 1. GET /healthz
    app-->>caller: 200
```

Data: none - nothing is stored

States: none - nothing changes over time

**Changes underneath**

| Front | Changes |
| --- | --- |
| shared code | none - `answer` is used as it is |

## Surface
| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /healthz` | none | `status` | `200` | anyone |

## Commands
None - a service, not a command

## Landing
None - nothing here is one-way, looked at again after 3de255b8, looked at again after 812bc372

## Criteria

### S1: the operator sees that the service runs (P1)

**Acceptance Criteria**

1. WHEN GET /healthz arrives THEN the system SHALL answer 200 with the JSON `{"status": "ok"}`
2. WHEN GET / arrives THEN the system SHALL answer 200 with the greeting as before

## Edge cases
| Case | Expected result, or criterion |
| --- | --- |
| a second request | the same answer |
| the path with a slash behind it | 404, as for any unknown path |

## Forgotten requirements
| Kind | Criterion, or does not apply, because |
| --- | --- |
| input limits | does not apply, because the answer is fixed and nothing is stored |
| partial failure | does not apply, because the answer is fixed and nothing is stored |
| repeats | does not apply, because the answer is fixed and nothing is stored |
| access | does not apply, because the answer is fixed and nothing is stored |
| order | does not apply, because the answer is fixed and nothing is stored |
| data lifetime | does not apply, because the answer is fixed and nothing is stored |
| observability | does not apply, because the answer is fixed and nothing is stored |
| failing dependencies | does not apply, because the answer is fixed and nothing is stored |
| state changes | does not apply, because the answer is fixed and nothing is stored |

## Live test
`curl -fsS http://127.0.0.1:8080/healthz`

## Out of scope
| Excluded | Why |
| --- | --- |
| metrics | the request does not ask for them |

## Assumptions
| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| no login is needed | open to anyone | the greeting is open too | n |

**Open questions:** no login is needed

## Answers
none - no question was asked

## Differences from the source
None - the product matches the source

## Sources
the request
