"""Import every model so SQLAlchemy's metadata (and therefore Alembic) knows all tables.

These imports exist only for their side effect of registering the models — they look
"unused" to linters, so `__all__` marks them as intentional. Add new models here.
"""

from app.modules.auth.models import RefreshToken
from app.modules.companies.models import Company, CompanyMembership
from app.modules.users.models import User

__all__ = ["Company", "CompanyMembership", "RefreshToken", "User"]
