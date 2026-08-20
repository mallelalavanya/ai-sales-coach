from collections.abc import Callable

from ..coach import SalesCoach


CoachFactory = Callable[[], SalesCoach]
