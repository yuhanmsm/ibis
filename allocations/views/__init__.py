"""The views of the application.

The views are grouped into modules. They are all imported here, so that
other code can keep using them as views.home, views.user_list, and so on.
"""

from .allocation_views import generate_allocation_view
from .policy_views import define_policies
from .project_views import dashboard, project_create, project_delete, project_export
from .session_views import home, log_in, log_out
from .user_management_views import (
    password,
    profile,
    superuser_required,
    user_create,
    user_delete,
    user_detail,
    user_list,
    user_update,
)
