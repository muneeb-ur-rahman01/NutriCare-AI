"""Role-based access control: one permission catalog, one role -> permission matrix.

Endpoints declare the *permission* they need (never a role name), so changing what a role may do is a
one-line edit here. Access to a specific patient's data additionally requires a relationship check
(care-team link + patient consent) in api/deps.get_link — RBAC alone never grants patient access.
"""
from __future__ import annotations

PERMISSIONS: dict[str, str] = {
    "self:manage": "Manage own profile, health details, meal plans, logs, consent and data",
    "education:read": "Read approved nutrition education",
    "catalog:read": "View the approved food and recipe catalog",
    "catalog:write": "Create and edit foods and recipes (saved as drafts)",
    "catalog:approve": "Approve or retire catalog items (never your own edits)",
    "patients:meal_planning": "Plan meals for patients who linked you as caregiver",
    "patients:clinical": "View linked patients and manage their care-plan constraints",
    "safety:review": "Review and resolve patient safety events",
    "users:manage": "Create staff accounts, change roles, deactivate, unlock and reset passwords",
    "audit:read": "Read the organisation audit log",
    "metrics:read": "View security, usage and safety metrics",
    "retention:run": "Run data-retention purges",
}

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "user": frozenset({"self:manage", "education:read", "catalog:read"}),
    "caregiver": frozenset({"patients:meal_planning", "education:read", "catalog:read"}),
    "clinician": frozenset({"patients:clinical", "safety:review", "education:read", "catalog:read"}),
    "curator": frozenset({"catalog:read", "catalog:write", "catalog:approve", "education:read"}),
    "admin": frozenset({"users:manage", "audit:read", "metrics:read", "retention:run", "catalog:read",
                        "catalog:approve", "education:read"}),
}

ROLE_LABELS = {
    "user": "Patient", "caregiver": "Caregiver", "clinician": "Clinician / Dietitian",
    "curator": "Nutrition content curator", "admin": "Administrator",
}
STAFF_ROLES = ("clinician", "caregiver", "curator", "admin")

assert all(p in PERMISSIONS for perms in ROLE_PERMISSIONS.values() for p in perms), "unknown permission in matrix"


def permissions_for(role: str) -> frozenset[str]:
    return ROLE_PERMISSIONS.get(role, frozenset())


def has_permission(role: str, permission: str) -> bool:
    return permission in permissions_for(role)


def matrix() -> dict:
    return {
        "roles": [{"role": r, "label": ROLE_LABELS[r], "permissions": sorted(p)} for r, p in ROLE_PERMISSIONS.items()],
        "permissions": [{"id": k, "description": v} for k, v in PERMISSIONS.items()],
    }
