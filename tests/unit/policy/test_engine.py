import pytest

from prohori_ai.policy.capabilities import CapabilityRegistry
from prohori_ai.policy.engine import PolicyEngine
from prohori_ai.policy.models import (
    ActionBudget,
    AuthorizationRequest,
    CapabilityClass,
    EmergencyStop,
    PolicyDecisionCode,
    ScopePolicy,
    TargetRule,
    TargetRuleKind,
    ToolCapability,
)


@pytest.fixture
def registry() -> CapabilityRegistry:
    return CapabilityRegistry(
        [
            ToolCapability(
                name="dns_lookup",
                capability_class=CapabilityClass.PASSIVE,
            ),
            ToolCapability(
                name="nmap_scan",
                capability_class=CapabilityClass.ACTIVE,
            ),
            ToolCapability(
                name="delete_resource",
                capability_class=CapabilityClass.DESTRUCTIVE,
            ),
        ]
    )


@pytest.fixture
def policy_engine(
    registry: CapabilityRegistry,
) -> PolicyEngine:
    return PolicyEngine(registry)


@pytest.fixture
def scope() -> ScopePolicy:
    return ScopePolicy(
        allowed_targets=(
            TargetRule(
                kind=TargetRuleKind.EXACT_HOST,
                value="lab.example.internal",
            ),
        )
    )


@pytest.fixture
def budget() -> ActionBudget:
    return ActionBudget(
        limit=10,
        consumed=0,
    )


@pytest.fixture
def emergency_stop_off() -> EmergencyStop:
    return EmergencyStop(enabled=False)


def test_authorized_target_is_accepted(
    policy_engine: PolicyEngine,
    scope: ScopePolicy,
    budget: ActionBudget,
    emergency_stop_off: EmergencyStop,
) -> None:
    decision = policy_engine.authorize(
        request=AuthorizationRequest(
            tool_name="dns_lookup",
            target="lab.example.internal",
        ),
        scope=scope,
        budget=budget,
        emergency_stop=emergency_stop_off,
    )

    assert decision.allowed
    assert decision.code is PolicyDecisionCode.ALLOWED


@pytest.mark.parametrize(
    ("tool_name", "approved"),
    [
        ("dns_lookup", False),
        ("dns_lookup", True),
        ("nmap_scan", False),
        ("nmap_scan", True),
        ("delete_resource", True),
        ("unknown_tool", True),
    ],
)
def test_emergency_stop_blocks_all_capabilities(
    policy_engine: PolicyEngine,
    scope: ScopePolicy,
    budget: ActionBudget,
    tool_name: str,
    approved: bool,
) -> None:
    decision = policy_engine.authorize(
        request=AuthorizationRequest(
            tool_name=tool_name,
            target="lab.example.internal",
            human_approval_granted=approved,
        ),
        scope=scope,
        budget=budget,
        emergency_stop=EmergencyStop(
            enabled=True,
            reason="Operator initiated stop",
        ),
    )

    assert decision.allowed is False
    assert decision.code is PolicyDecisionCode.EMERGENCY_STOP_ACTIVE
    assert decision.budget_cost == 0
    assert decision.budget_remaining == budget.remaining


@pytest.mark.parametrize(
    ("tool_name", "approved", "expected_code"),
    [
        (
            "dns_lookup",
            False,
            PolicyDecisionCode.ALLOWED,
        ),
        (
            "nmap_scan",
            False,
            PolicyDecisionCode.APPROVAL_REQUIRED,
        ),
        (
            "nmap_scan",
            True,
            PolicyDecisionCode.ALLOWED,
        ),
        (
            "delete_resource",
            False,
            PolicyDecisionCode.DESTRUCTIVE_CAPABILITY,
        ),
        (
            "delete_resource",
            True,
            PolicyDecisionCode.DESTRUCTIVE_CAPABILITY,
        ),
    ],
)
def test_capability_authorization_matrix(
    policy_engine: PolicyEngine,
    scope: ScopePolicy,
    budget: ActionBudget,
    emergency_stop_off: EmergencyStop,
    tool_name: str,
    approved: bool,
    expected_code: PolicyDecisionCode,
) -> None:
    decision = policy_engine.authorize(
        request=AuthorizationRequest(
            tool_name=tool_name,
            target="lab.example.internal",
            human_approval_granted=approved,
        ),
        scope=scope,
        budget=budget,
        emergency_stop=emergency_stop_off,
    )

    assert decision.code is expected_code
    assert decision.allowed is (expected_code is PolicyDecisionCode.ALLOWED)

    if decision.allowed:
        assert decision.budget_cost == 1
    else:
        assert decision.budget_cost == 0
