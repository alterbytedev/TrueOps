"""Flask extension instances.

Extensions are created here (without an app) and initialised in
``flask_app/__init__.py`` via ``ext.init_app(app)`` so they can be imported
anywhere without circular dependencies.
"""

from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

login_manager = LoginManager()
csrf = CSRFProtect()
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["200 per minute"],
    storage_uri="memory://",
)
