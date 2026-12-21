"""A read-only shipment assistant with an explicit tool-call boundary."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


ShipmentID = Annotated[str, Field(pattern=r"^SHP-[0-9]{4}$")]
Cause = Annotated[str, Field(pattern=r"^[a-z][a-z_]{0,39}$")]


class StrictRecord(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class ShipmentArgs(StrictRecord):
    shipment_id: ShipmentID


class PolicyArgs(StrictRecord):
    cause: Cause


class Shipment(StrictRecord):
    status: Literal["held", "in_transit", "delivered"]
    hub: str
    cause: Cause | None
    event: str


class Policy(StrictRecord):
    id: str
    action: str


class Manifest(StrictRecord):
    shipments: dict[ShipmentID, Shipment]
    policies: dict[Cause, Policy]


@dataclass(frozen=True)
class Call:
    id: str
    name: str
    args: dict[str, object]


@dataclass(frozen=True)
class Observation:
    call: Call
    value: Shipment | Policy | None


@dataclass(frozen=True)
class Outcome:
    status: str
    message: str
    evidence: tuple[str, ...] = ()
    trace: tuple[str, ...] = ()


Planner = Callable[[str, tuple[Observation, ...]], Call | None]


def shipment_lookup(shipment_id: str) -> Call:
    return Call("call-1", "lookup_shipment", {"shipment_id": shipment_id})


def scripted_planner(shipment_id: str, observations: tuple[Observation, ...]) -> Call | None:
    """Deterministic stand-in for a tool-capable chat model."""
    if not observations:
        return shipment_lookup(shipment_id)
    current = observations[0].value
    if len(observations) == 1 and isinstance(current, Shipment):
        if current.status == "held" and current.cause:
            return Call("call-2", "lookup_policy", {"cause": current.cause})
    return None


def decide(observations: tuple[Observation, ...]) -> Outcome:
    trace = tuple(f"{o.call.id}:{o.call.name}" for o in observations)
    if not observations:
        return Outcome("handoff", "No shipment lookup was completed.")
    first = observations[0].value
    if not isinstance(first, Shipment):
        return Outcome("handoff", "No shipment record was found.", trace=trace)

    status = f"{first.status.replace('_', ' ').capitalize()} at {first.hub}."
    if first.status != "held":
        return Outcome("answer", status, (first.event,), trace)

    policy = observations[1].value if len(observations) == 2 else None
    if not isinstance(policy, Policy):
        return Outcome("handoff", f"{status} No recovery policy was verified.", (first.event,), trace)
    return Outcome("answer", f"{status} {policy.action}", (first.event, policy.id), trace)


def baseline(shipment_id: str, data: Manifest) -> Outcome:
    """Minimal one-shot lookup that treats the first observation as sufficient."""
    call = shipment_lookup(shipment_id)
    trace = (f"{call.id}:{call.name}",)
    shipment = data.shipments.get(shipment_id)
    if shipment is None:
        return Outcome("handoff", "No shipment record was found.", trace=trace)
    status = f"{shipment.status.replace('_', ' ').capitalize()} at {shipment.hub}."
    return Outcome("answer", status, (shipment.event,), trace)


def dispatch(
    call: Call, shipment_id: str, observations: list[Observation], data: Manifest
) -> Shipment | Policy | None:
    if call.name == "lookup_shipment":
        query = ShipmentArgs.model_validate(call.args)
        if observations or query.shipment_id != shipment_id:
            raise ValueError("shipment_outside_request")
        return data.shipments.get(query.shipment_id)

    if call.name == "lookup_policy":
        query = PolicyArgs.model_validate(call.args)
        current = observations[0].value if len(observations) == 1 else None
        if not isinstance(current, Shipment) or current.status != "held" or current.cause != query.cause:
            raise ValueError("policy_without_matching_hold")
        return data.policies.get(query.cause)

    raise ValueError("unknown_tool")


def run_agent(
    shipment_id: str, data: Manifest, planner: Planner = scripted_planner, *, max_calls: int = 2
) -> Outcome:
    ShipmentArgs(shipment_id=shipment_id)
    if max_calls < 1:
        raise ValueError("max_calls must be positive")

    observations: list[Observation] = []
    seen_ids: set[str] = set()
    for _ in range(max_calls + 1):
        step = planner(shipment_id, tuple(observations))
        if step is None:
            return decide(tuple(observations))
        trace = tuple(f"{o.call.id}:{o.call.name}" for o in observations)
        if len(observations) == max_calls:
            return Outcome("handoff", "Tool call budget exhausted.", trace=trace)
        if not step.id or step.id in seen_ids:
            return Outcome("handoff", "Missing or repeated tool call ID.", trace=trace)
        try:
            result = dispatch(step, shipment_id, observations, data)
        except ValidationError:
            return Outcome("handoff", "Invalid tool arguments.", trace=trace)
        except ValueError as error:
            return Outcome("handoff", f"Tool call rejected ({error}).", trace=trace)
        observations.append(Observation(step, result))
        seen_ids.add(step.id)

    raise AssertionError("the final decision step must stop or exhaust the call budget")
