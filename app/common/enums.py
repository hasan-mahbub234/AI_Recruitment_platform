"""Enumerations shared across modules.

`StrEnum` members are real strings (`CompanyRole.OWNER == "owner"`), so they
serialize to JSON and compare against database values without conversion.
"""

from enum import StrEnum


class CompanyRole(StrEnum):
    """A user's role inside one company. Permissions per role live in common/permissions.py."""

    OWNER = "owner"
    ADMIN = "admin"
    RECRUITER = "recruiter"
    HIRING_MANAGER = "hiring_manager"
    INTERVIEWER = "interviewer"


class MembershipStatus(StrEnum):
    ACTIVE = "active"  # can act inside the company
    INVITED = "invited"  # invitation sent, not accepted yet (used with CompanyInvitation later)
    SUSPENDED = "suspended"  # access paused by a company admin; history is kept


class CompanyStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"  # set by the platform super admin; blocks all company access
