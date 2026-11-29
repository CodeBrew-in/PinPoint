"""The admin area: who may use it, statistics, people, reports, the audit log and the server response numbers."""
import pytest

from images import PNG
from test_removal import new_map, new_place, upload

API = "/api/v1"


@pytest.fixture(autouse=True)
def _fresh_metrics():
    from app.services import metrics

    metrics.reset()
    yield
    metrics.reset()


@pytest.fixture
def admin(client, make_user, monkeypatch):
    """An account listed in ADMIN_EMAILS (the address must exist first: unregistered listed addresses cannot be claimed)."""
    headers = make_user("boss@pinpoint.com", username="boss")
    monkeypatch.setenv("ADMIN_EMAILS", "boss@pinpoint.com")
    return headers


def uid(client, headers) -> int:
    return client.get(f"{API}/auth/me", headers=headers).json()["id"]


# ---------- who may enter ----------

ADMIN_ROUTES = [
    ("GET", "/admin/stats"),
    ("GET", "/admin/users"),
    ("GET", "/admin/users/1"),
    ("POST", "/admin/users/1/suspend"),
    ("POST", "/admin/users/1/unsuspend"),
    ("POST", "/admin/users/1/verify-email"),
    ("PUT", "/admin/users/1/role"),
    ("DELETE", "/admin/users/1"),
    ("GET", "/admin/reports"),
    ("GET", "/admin/audit"),
]


@pytest.mark.parametrize("method,path", ADMIN_ROUTES)
def test_guests_get_401(client, method, path):
    assert client.request(method, f"{API}{path}").status_code == 401


@pytest.mark.parametrize("method,path", ADMIN_ROUTES)
def test_normal_users_and_moderators_get_403(client, make_user, monkeypatch, method, path):
    member = make_user()
    mod = make_user("mod@pinpoint.com", username="mod")
    monkeypatch.setenv("MODERATOR_EMAILS", "mod@pinpoint.com")

    assert client.request(method, f"{API}{path}", headers=member).status_code == 403
    assert client.request(method, f"{API}{path}", headers=mod).status_code == 403


def test_the_role_shown_to_the_website(client, make_user, admin, monkeypatch):
    mod = make_user("mod@pinpoint.com", username="mod")
    member = make_user()
    monkeypatch.setenv("MODERATOR_EMAILS", "mod@pinpoint.com")

    assert client.get(f"{API}/auth/me", headers=admin).json()["role"] == "admin"
    assert client.get(f"{API}/auth/me", headers=mod).json()["role"] == "moderator"
    assert client.get(f"{API}/auth/me", headers=member).json()["role"] == "member"


def test_an_unregistered_admin_address_cannot_be_claimed(client, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "future-boss@pinpoint.com")

    reply = client.post(f"{API}/auth/signup", json={"email": "future-boss@pinpoint.com", "password": "password123"})

    assert reply.status_code == 400


def test_an_admin_needs_a_confirmed_address_when_confirmation_is_required(client, admin, monkeypatch):
    monkeypatch.setenv("EMAIL_VERIFICATION", "required")
    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")

    assert client.get(f"{API}/admin/stats", headers=admin).status_code == 403  # listed, but not confirmed


def test_an_admin_made_on_the_page_works_without_the_settings_list(client, admin, make_user, monkeypatch):
    second = make_user("second@pinpoint.com", username="second")
    assert client.put(f"{API}/admin/users/{uid(client, second)}/role", json={"role": "admin"}, headers=admin).status_code == 200
    monkeypatch.delenv("ADMIN_EMAILS")  # the page-made admin is stored on the account, not in the settings

    assert client.get(f"{API}/admin/stats", headers=second).status_code == 200


# ---------- statistics ----------


def test_stats_match_the_data(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    bob = make_user("bob@pinpoint.com", username="bob")
    public_map = new_map(client, alice, "public", "Open map")
    new_map(client, alice, "private", "Secret map")
    place = new_place(client, alice, public_map)
    assert upload(client, alice, place).status_code in (200, 201)
    client.post(f"{API}/locations/{place}/reports", json={"kind": "spam", "note": "x"}, headers=bob)

    data = client.get(f"{API}/admin/stats", headers=admin).json()

    assert data["users"]["total"] == 3  # boss, alice, bob
    assert data["users"]["new_7_days"] == 3 and data["users"]["suspended"] == 0
    assert data["maps"] == {"total": 2, "public": 1, "private": 1, "hidden": 0}
    assert data["content"]["places"] == 1 and data["content"]["photos"] == 1 and data["content"]["photo_bytes"] > 0
    assert data["reports"] == {"open": 1, "resolved": 0}
    assert len(data["signups_per_day"]) == 30 and data["signups_per_day"][-1]["count"] == 3


def test_stats_include_the_server_response_numbers(client, admin):
    client.get(f"{API}/admin/stats", headers=admin)
    client.get(f"{API}/maps/99999")  # a 404 for a guest

    server = client.get(f"{API}/admin/stats", headers=admin).json()["server"]

    assert server["today"]["requests"] >= 3
    assert server["today"]["errors_4xx"] >= 1
    assert len(server["per_day"]) == 30
    assert server["last_30_days"]["error_rate_percent"] == 0  # only 5xx count as errors there


def test_the_health_check_is_not_counted(client, admin):
    from app.db.database import get_db
    from app.services import metrics

    db = client.app.dependency_overrides[get_db]()
    metrics.reset()  # the admin fixture made its own requests
    client.get(f"{API}/health")

    assert sum(day["requests"] for day in metrics.history(db)) == 0


def test_request_counts_are_written_to_the_database(client):
    from app.db.database import get_db
    from app.models.stats import DailyStat
    from app.services import metrics

    db = client.app.dependency_overrides[get_db]()
    metrics.record(200, 40)
    metrics.record(404, 20)
    metrics.record(500, 60)

    assert metrics.flush(db) == 1
    row = db.query(DailyStat).one()
    assert (row.requests, row.errors_4xx, row.errors_5xx, row.total_ms) == (3, 1, 1, 120)

    metrics.record(200, 30)
    metrics.flush(db)
    db.refresh(row)
    assert (row.requests, row.total_ms) == (4, 150)  # added to the same day, not replaced


# ---------- people ----------


def test_user_list_search_and_counts(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    make_user("bob@pinpoint.com", username="bob")
    new_map(client, alice)

    found = client.get(f"{API}/admin/users?search=ALI", headers=admin).json()
    everyone = client.get(f"{API}/admin/users", headers=admin).json()

    assert [u["username"] for u in found["items"]] == ["alice"] and found["items"][0]["maps"] == 1
    assert everyone["total"] == 3
    assert "password" not in str(everyone).lower()


def test_user_search_treats_percent_literally(client, admin, make_user):
    make_user("alice@pinpoint.com", username="alice")

    assert client.get(f"{API}/admin/users?search=%25", headers=admin).json()["items"] == []


def test_user_list_can_filter_by_role(client, admin, make_user):
    make_user("alice@pinpoint.com", username="alice")

    admins = client.get(f"{API}/admin/users?role=admin", headers=admin).json()["items"]
    members = client.get(f"{API}/admin/users?role=member", headers=admin).json()["items"]

    assert [u["username"] for u in admins] == ["boss"]
    assert [u["username"] for u in members] == ["alice"]


def test_user_detail_shows_activity(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    bob = make_user("bob@pinpoint.com", username="bob")
    place = new_place(client, alice)
    upload(client, alice, place)
    client.post(f"{API}/locations/{place}/reports", json={"kind": "spam", "note": "x"}, headers=bob)

    detail = client.get(f"{API}/admin/users/{uid(client, alice)}", headers=admin).json()

    assert detail["places"] == 1 and detail["photos"] == 1 and detail["reports_against_their_places"] == 1
    assert client.get(f"{API}/admin/users/999999", headers=admin).status_code == 404


def test_suspended_people_cannot_sign_in_or_use_the_api(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    alice_id = uid(client, alice)

    reply = client.post(f"{API}/admin/users/{alice_id}/suspend", json={"reason": "spam links"}, headers=admin)
    assert reply.status_code == 200 and reply.json()["suspended"] is True

    assert client.get(f"{API}/auth/me", headers=alice).status_code == 403  # the token they already hold
    login = client.post(f"{API}/auth/login", json={"email": "alice@pinpoint.com", "password": "password123"})
    assert login.status_code == 403 and "suspended" in login.json()["detail"]
    wrong = client.post(f"{API}/auth/login", json={"email": "alice@pinpoint.com", "password": "not-the-password"})
    assert wrong.status_code == 401  # a wrong password reveals nothing about the account
    assert client.post(f"{API}/maps", json={"title": "x", "visibility": "public"}, headers=alice).status_code == 403

    client.post(f"{API}/admin/users/{alice_id}/unsuspend", headers=admin)
    assert client.get(f"{API}/auth/me", headers=alice).status_code == 200


def test_a_suspension_needs_a_reason(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")

    assert client.post(f"{API}/admin/users/{uid(client, alice)}/suspend", json={"reason": " "}, headers=admin).status_code == 422
    assert client.post(f"{API}/admin/users/{uid(client, alice)}/suspend", json={}, headers=admin).status_code == 422


def test_admins_cannot_suspend_or_delete_themselves_or_each_other(client, admin, make_user):
    second = make_user("second@pinpoint.com", username="second")
    client.put(f"{API}/admin/users/{uid(client, second)}/role", json={"role": "admin"}, headers=admin)
    me, other = uid(client, admin), uid(client, second)

    for target in (me, other):
        assert client.post(f"{API}/admin/users/{target}/suspend", json={"reason": "test"}, headers=admin).status_code == 400
        assert client.delete(f"{API}/admin/users/{target}", headers=admin).status_code == 400


def test_roles_can_be_changed_from_the_page_with_limits(client, admin, make_user, monkeypatch):
    alice = make_user("alice@pinpoint.com", username="alice")
    mod = make_user("mod@pinpoint.com", username="mod")
    monkeypatch.setenv("MODERATOR_EMAILS", "mod@pinpoint.com")
    alice_id = uid(client, alice)

    assert client.get(f"{API}/reports", headers=alice).status_code == 403
    assert client.put(f"{API}/admin/users/{alice_id}/role", json={"role": "moderator"}, headers=admin).status_code == 200
    assert client.get(f"{API}/auth/me", headers=alice).json()["role"] == "moderator"
    assert client.get(f"{API}/reports", headers=alice).status_code == 200
    assert client.put(f"{API}/admin/users/{alice_id}/role", json={"role": "user"}, headers=admin).status_code == 200
    assert client.get(f"{API}/reports", headers=alice).status_code == 403

    # not yourself, not someone listed in the server settings, not an invented role
    assert client.put(f"{API}/admin/users/{uid(client, admin)}/role", json={"role": "user"}, headers=admin).status_code == 400
    assert client.put(f"{API}/admin/users/{uid(client, mod)}/role", json={"role": "user"}, headers=admin).status_code == 400
    assert client.put(f"{API}/admin/users/{alice_id}/role", json={"role": "owner"}, headers=admin).status_code == 422


def test_an_admin_can_confirm_an_address_by_hand(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    alice_id = uid(client, alice)
    assert client.get(f"{API}/auth/me", headers=alice).json()["email_verified"] is False

    assert client.post(f"{API}/admin/users/{alice_id}/verify-email", headers=admin).json()["email_verified"] is True
    assert client.get(f"{API}/auth/me", headers=alice).json()["email_verified"] is True


def test_deleting_a_user_removes_everything_they_own(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    public_map = new_map(client, alice, "public", "Open map")
    place = new_place(client, alice, public_map)
    upload(client, alice, place)

    assert client.delete(f"{API}/admin/users/{uid(client, alice)}", headers=admin).status_code == 204

    assert client.get(f"{API}/maps/{public_map}").status_code == 404
    assert client.post(f"{API}/auth/login", json={"email": "alice@pinpoint.com", "password": "password123"}).status_code == 401
    assert client.delete(f"{API}/admin/users/999999", headers=admin).status_code == 404


# ---------- reports and the audit log ----------


def test_reports_list_includes_resolved_ones(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    bob = make_user("bob@pinpoint.com", username="bob")
    first, second = new_place(client, alice, name="One"), new_place(client, alice, name="Two")
    for place in (first, second):
        client.post(f"{API}/locations/{place}/reports", json={"kind": "spam", "note": "x"}, headers=bob)
    report_id = client.get(f"{API}/admin/reports?status=open", headers=admin).json()["items"][0]["id"]
    client.post(f"{API}/reports/{report_id}/resolve", json={"action": "dismiss"}, headers=admin)

    everything = client.get(f"{API}/admin/reports", headers=admin).json()
    open_only = client.get(f"{API}/admin/reports?status=open", headers=admin).json()
    dismissed = client.get(f"{API}/admin/reports?status=dismissed", headers=admin).json()

    assert everything["total"] == 2 and open_only["total"] == 1 and dismissed["total"] == 1
    assert {"place_name", "map_title", "kind", "reporter_username", "status"} <= set(everything["items"][0])
    assert client.get(f"{API}/admin/reports?status=weird", headers=admin).status_code == 422


def test_every_admin_change_is_in_the_audit_log(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    alice_id = uid(client, alice)
    client.post(f"{API}/admin/users/{alice_id}/suspend", json={"reason": "spam links"}, headers=admin)
    client.post(f"{API}/admin/users/{alice_id}/unsuspend", headers=admin)
    client.put(f"{API}/admin/users/{alice_id}/role", json={"role": "moderator"}, headers=admin)
    client.post(f"{API}/admin/users/{alice_id}/verify-email", headers=admin)
    client.delete(f"{API}/admin/users/{alice_id}", headers=admin)

    log = client.get(f"{API}/admin/audit", headers=admin).json()
    actions = [e["action"] for e in log["items"]]

    for expected in ("user_suspended", "user_unsuspended", "role_changed", "email_confirmed_by_admin", "user_deleted_by_admin"):
        assert expected in actions
    suspended = next(e for e in log["items"] if e["action"] == "user_suspended")
    assert suspended["actor"] == "boss" and suspended["detail"] == "spam links" and suspended["target_id"] == alice_id
    only = client.get(f"{API}/admin/audit?action=role_changed", headers=admin).json()
    assert only["total"] == 1 and only["items"][0]["detail"] == "user to moderator"
