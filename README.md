# Shipment Tool Agent

A read-only shipment support lab with a one-shot baseline and an observation-driven Python loop. Both read the same synthetic shipment manifest and recovery policies. The demo uses a scripted planner, so it needs no model provider, API key, or network access at runtime.

## Run locally

Open the repository root in a POSIX shell with Python 3.12 available.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip --disable-pip-version-check install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
python -m shipment_agent baseline SHP-2048
python -m shipment_agent agent SHP-2048
python -m shipment_agent agent SHP-2048 --max-calls 1
python -m shipment_agent agent SHP-2086
python -m shipment_agent benchmark
```

Python 3.12.16 passed 10 unit tests. The one-shot baseline passed 3 of 6 fixed cases and the guarded loop passed 6 of 6. The score counts exact statuses and evidence lists and checks for the required message text. It measures behavior on this fixture. See the [actual terminal output](runs/verification.txt).

## How requests turn into decisions

[Editable Mermaid source](diagrams/tool-loop.mmd) · [Rendered diagram](diagrams/tool-loop.svg)

1. Look up the shipment in the request.
2. For a hold with a known cause, use that observed cause as the recovery-policy lookup argument.
3. Return the facts with scan and policy IDs, or hand off when the required observation is missing.

The runner enforces a call budget, unique call IDs, an allowed tool set, strict arguments, and request-scoped inputs. For a policy lookup it checks that the reason comes from the held shipment just observed. The final response comes from typed records. Running the lab cannot change shipments or contact operators.

- [Module entry point](shipment_agent/__main__.py)
- [Tool definitions and loop](shipment_agent/agent.py)
- [Shipment and policy fixture](data/manifest.json)
- [Benchmark cases](data/cases.json)
- [Regression tests](tests/test_shipment_agent.py)

With live backends, authorize shipment visibility at the data source, enforce wall-clock deadlines, record snapshot freshness, and evaluate planner quality using actual model responses. The fixture is synchronous and in-memory. Its tool counts explain the execution path and do not estimate production latency or token use.

Authored by `krpraveen0`.
