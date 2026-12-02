"""Morning health check on Telegram: when it is sent and how a task's status is read."""
import os, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import health

NOW = datetime(2026, 12, 3, 9, 5, tzinfo=health.IST)       # Thursday


def test_due_once_per_weekday_after_9():
    assert health.due({}, NOW) and not health.due({"health_sent": "2026-12-03"}, NOW)
    assert not health.due({}, NOW.replace(hour=8, minute=59))
    assert not health.due({}, datetime(2026, 12, 5, 10, 0, tzinfo=health.IST))      # Saturday


def test_status_rules():
    robot = {"id": "robot", "last": ""}
    assert health.status(robot, NOW, {"robot": {"last": NOW - timedelta(hours=1)}})[0] == "ok"
    assert health.status(robot, NOW, {"robot": {"last": NOW - timedelta(hours=20)}})[0] == "wait"
    assert health.status(robot, NOW, {"robot": {"failed": True}})[0] == "late"
    assert health.status({"id": "monthly", "monthly": True, "last": "2026-12-01"}, NOW, {})[0] == "ok"
    assert health.status({"id": "monthly", "monthly": True, "last": "2026-11-01"}, NOW, {})[0] == "late"
    assert health.status({"id": "x", "every_h": 24 * 9, "last": "2026-11-20"}, NOW, {})[0] == "late"
    assert health.status({"id": "login", "login": {"ok": False}}, NOW, {})[0] == "late"
    assert health.status({"id": "alerts", "market": True}, NOW, {})[0] == "skip"


if __name__ == "__main__":
    test_due_once_per_weekday_after_9(); test_status_rules()
    print("Morning check OK")
