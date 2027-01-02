"""
API路由模块
"""

from flask import Blueprint

graph_bp = Blueprint('graph', __name__)
simulation_bp = Blueprint('simulation', __name__)
report_bp = Blueprint('report', __name__)

from ......MiroFish_App.backend.app.api import graph  # noqa: E402, F401
from ......MiroFish_App.backend.app.api import simulation  # noqa: E402, F401
from ......MiroFish_App.backend.app.api import report  # noqa: E402, F401

