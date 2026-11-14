import pytest

from app.common.enums import CompanyRole as R
from app.common.permissions import ROLE_PERMISSIONS, has_permission
from app.common.permissions import Permission as P

# The intended matrix, written out by hand. If someone edits ROLE_PERMISSIONS,
# this test forces them to update the spec here too, on purpose.
EXPECTED = {
    R.OWNER: set(P),
    R.ADMIN: set(P),
    R.RECRUITER: {P.COMPANY_READ, P.MEMBERS_READ, P.JOBS_READ, P.JOBS_MANAGE},
    R.HIRING_MANAGER: {P.COMPANY_READ, P.MEMBERS_READ, P.JOBS_READ},
    R.INTERVIEWER: {P.COMPANY_READ, P.JOBS_READ},
}


def test_every_role_has_a_permission_set():
    assert set(ROLE_PERMISSIONS) == set(R)


@pytest.mark.parametrize("role", list(R))
@pytest.mark.parametrize("permission", list(P))
def test_permission_matrix(role, permission):
    assert has_permission(role, permission) == (permission in EXPECTED[role])


def test_matrix_is_read_only():
    with pytest.raises(TypeError):
        ROLE_PERMISSIONS[R.INTERVIEWER] = frozenset(P)  # type: ignore[index]
    with pytest.raises(AttributeError):
        ROLE_PERMISSIONS[R.INTERVIEWER].add(P.MEMBERS_MANAGE)  # type: ignore[attr-defined]
