"""Role-based access control. Least-privilege: each role maps to explicit permissions."""
from __future__ import annotations

ROLES = ("SYSTEM_ADMIN", "AUTHORITY", "DISPATCHER", "PARAMEDIC", "DRIVER", "ANALYST")

# Permission verbs: module:action
_ALL = [
    "roads:read", "roads:write",
    "sensors:read", "sensors:write",
    "risk:read", "risk:evaluate",
    "near_miss:read", "near_miss:write",
    "incidents:read", "incidents:write", "incidents:verify",
    "ambulances:read", "ambulances:write",
    "hospitals:read", "hospitals:write",
    "emergency:read", "emergency:assign",
    "analytics:read",
    "alerts:read", "alerts:write",
    "simulation:run",
    "users:read", "users:write",
    "profile:read",
    "audit:read",
    "health:read",
    "settings:read", "settings:write",
]

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "SYSTEM_ADMIN": set(_ALL),
    "AUTHORITY": {"roads:read", "roads:write", "sensors:read", "sensors:write", "risk:read", "risk:evaluate",
                  "near_miss:read", "near_miss:write", "incidents:read", "incidents:write", "incidents:verify",
                  "ambulances:read", "hospitals:read", "hospitals:write", "emergency:read", "emergency:assign",
                  "analytics:read", "alerts:read", "alerts:write", "simulation:run", "users:read",
                  "profile:read",
    "audit:read", "health:read", "settings:read"},
    "DISPATCHER": {"roads:read", "sensors:read", "risk:read", "near_miss:read",
                   "incidents:read", "incidents:write", "incidents:verify",
                   "ambulances:read", "ambulances:write", "hospitals:read",
                   "emergency:read", "emergency:assign",
                   "analytics:read", "alerts:read", "alerts:write", "simulation:run",
                   "health:read", "profile:read"},
    "PARAMEDIC": {"roads:read", "incidents:read", "ambulances:read", "hospitals:read",
                  "emergency:read", "alerts:read", "health:read", "profile:read"},
    "DRIVER": {"risk:read", "alerts:read", "alerts:write", "incidents:write", "roads:read",
               "near_miss:write", "profile:read"},
    "ANALYST": {"roads:read", "risk:read", "near_miss:read", "incidents:read",
                "ambulances:read", "hospitals:read", "analytics:read", "alerts:read",
                "health:read", "profile:read"},
}

# Endpoint guards — used by API dependencies
def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())
