"""Admin controls: hide and unhide, removing maps and places, bulk actions, site settings and CSV export."""
import csv
import io

import pytest

from test_admin import API, uid  # noqa: F401  (uid is used below)
from test_removal import new_map, new_place, upload


@pytest.fixture(autouse=True)
def _fresh_metrics():
    from app.services import metrics

    metrics.reset()
    yield
    metrics.reset()


@pytest.fixture
def admin(client, make_user, monkeypatch):
    headers = make_user("boss@pinpoint.com", username="boss")
    monkeypatch.setenv("ADMIN_EMAILS", "boss@pinpoint.com")
    return headers


def pins(client, headers=None):
    reply = client.get(f"{API}/locations?bbox=70,20,80,40", headers=headers or {})
    return [p["name"] for p in reply.json()["items"]]


def public_titles(client, headers=None):
    return [m["title"] for m in client.get(f"{API}/maps?scope=public", headers=headers or {}).json()["items"]]


# ---------- hiding ----------


def test_a_hidden_map_disappears_for_everyone_but_admins(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    map_id = new_map(client, alice, "public", "Open map")
    place = new_place(client, alice, map_id, "Qila")
    photo = upload(client, alice, place).json()
    assert client.post(f"{API}/admin/maps/{map_id}/hide", json={"reason": "rude title"}, headers=admin).status_code == 200

    assert client.get(f"{API}/maps/{map_id}").status_code == 404  # guest
    assert client.get(f"{API}/maps/{map_id}", headers=alice).status_code == 404  # even the owner
    assert client.get(f"{API}/maps/{map_id}/locations", headers=alice).status_code == 404
    assert client.get(f"{API}/locations/{place}", headers=alice).status_code == 404
    assert "Open map" not in public_titles(client) and "Open map" not in public_titles(client, alice)
    mine = client.get(f"{API}/maps?scope=mine", headers=alice).json()["items"]
    assert mine == []
    assert "Qila" not in pins(client) and "Qila" not in pins(client, alice)
    assert client.get(photo["url"]).status_code == 404  # a still-valid signed link stops working too

    assert client.get(f"{API}/maps/{map_id}", headers=admin).status_code == 200  # admins still see it
    assert "Open map" in public_titles(client, admin)
    assert "Qila" in pins(client, admin)


def test_unhiding_restores_everything(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    map_id = new_map(client, alice, "public", "Open map")
    place = new_place(client, alice, map_id, "Qila")
    photo = upload(client, alice, place).json()
    client.post(f"{API}/admin/maps/{map_id}/hide", headers=admin)

    assert client.post(f"{API}/admin/maps/{map_id}/unhide", headers=admin).json()["hidden"] is False

    assert client.get(f"{API}/maps/{map_id}").status_code == 200
    assert "Open map" in public_titles(client) and "Qila" in pins(client)
    assert client.get(photo["url"]).status_code == 200


def test_a_hidden_place_leaves_the_rest_of_the_map_alone(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    map_id = new_map(client, alice, "public", "Open map")
    first, second = new_place(client, alice, map_id, "One"), new_place(client, alice, map_id, "Two")
    photo = upload(client, alice, first).json()
    assert client.post(f"{API}/admin/places/{first}/hide", headers=admin).status_code == 200

    guest_view = client.get(f"{API}/maps/{map_id}").json()
    assert guest_view["place_count"] == 1 and [p["name"] for p in guest_view["pins"]] == ["Two"]
    assert [p["name"] for p in client.get(f"{API}/maps/{map_id}/locations").json()["items"]] == ["Two"]
    assert client.get(f"{API}/locations/{first}").status_code == 404
    assert client.get(f"{API}/locations/{first}", headers=alice).status_code == 404
    assert pins(client) == ["Two"]
    assert client.get(photo["url"]).status_code == 404
    assert client.post(f"{API}/locations/{first}/reports", json={"kind": "spam", "note": "x"}, headers=alice).status_code == 404

    admin_view = client.get(f"{API}/maps/{map_id}", headers=admin).json()
    assert admin_view["place_count"] == 2

    client.post(f"{API}/admin/places/{first}/unhide", headers=admin)
    assert sorted(pins(client)) == ["One", "Two"]
    _ = second


def test_hidden_items_are_counted_as_hidden_in_the_stats(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    map_id = new_map(client, alice, "public", "Open map")
    place = new_place(client, alice, map_id)
    client.post(f"{API}/admin/maps/{map_id}/hide", headers=admin)
    client.post(f"{API}/admin/places/{place}/hide", headers=admin)

    data = client.get(f"{API}/admin/stats", headers=admin).json()

    assert data["maps"] == {"total": 1, "public": 0, "private": 0, "hidden": 1}
    assert data["content"]["hidden_places"] == 1


# ---------- maps and places lists, removal ----------


def test_admin_lists_every_map_and_place_including_private_ones(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    public_map = new_map(client, alice, "public", "Open map")
    private_map = new_map(client, alice, "private", "Secret map")
    new_place(client, alice, public_map, "Qila")
    new_place(client, alice, private_map, "Hidden spot")

    all_maps = client.get(f"{API}/admin/maps", headers=admin).json()
    private_only = client.get(f"{API}/admin/maps?visibility=private", headers=admin).json()
    found = client.get(f"{API}/admin/places?search=qila", headers=admin).json()
    literal = client.get(f"{API}/admin/places?search=%25", headers=admin).json()

    assert all_maps["total"] == 2 and [m["title"] for m in private_only["items"]] == ["Secret map"]
    assert all_maps["items"][0]["owner_username"] == "alice"
    assert [p["name"] for p in found["items"]] == ["Qila"] and found["items"][0]["map_title"] == "Open map"
    assert literal["items"] == []
    assert client.get(f"{API}/admin/places?hidden=true", headers=admin).json()["total"] == 0


def test_admin_can_remove_a_public_map_a_place_and_a_photo(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    map_id = new_map(client, alice, "public", "Open map")
    place = new_place(client, alice, map_id, "Qila")
    photo = upload(client, alice, place).json()

    assert client.delete(f"{API}/admin/places/{place}/photos/{photo['id']}", headers=admin).status_code == 204
    assert client.delete(f"{API}/admin/places/{place}/photos/{photo['id']}", headers=admin).status_code == 404
    assert client.delete(f"{API}/admin/places/{place}", headers=admin).status_code == 204
    assert client.get(f"{API}/locations/{place}").status_code == 404
    assert client.delete(f"{API}/admin/maps/{map_id}", headers=admin).status_code == 204
    assert client.get(f"{API}/maps/{map_id}").status_code == 404
    assert client.delete(f"{API}/admin/maps/{map_id}", headers=admin).status_code == 404


def test_these_routes_need_an_admin(client, make_user, monkeypatch):
    member = make_user()
    mod = make_user("mod@pinpoint.com", username="mod")
    monkeypatch.setenv("MODERATOR_EMAILS", "mod@pinpoint.com")
    routes = [
        ("GET", "/admin/maps"), ("POST", "/admin/maps/1/hide"), ("POST", "/admin/maps/1/unhide"), ("DELETE", "/admin/maps/1"),
        ("GET", "/admin/places"), ("POST", "/admin/places/1/hide"), ("POST", "/admin/places/1/unhide"), ("DELETE", "/admin/places/1"),
        ("DELETE", "/admin/places/1/photos/1"), ("POST", "/admin/reports/bulk"), ("POST", "/admin/places/bulk"),
        ("GET", "/admin/settings"), ("PUT", "/admin/settings"), ("GET", "/admin/export/users.csv"),
    ]
    for method, path in routes:
        assert client.request(method, f"{API}{path}").status_code == 401, path
        assert client.request(method, f"{API}{path}", headers=member).status_code == 403, path
        assert client.request(method, f"{API}{path}", headers=mod).status_code == 403, path


# ---------- bulk ----------


def test_bulk_report_actions(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    bob = make_user("bob@pinpoint.com", username="bob")
    places = [new_place(client, alice, name=f"Place {i}") for i in range(3)]
    for place in places:
        client.post(f"{API}/locations/{place}/reports", json={"kind": "spam", "note": "x"}, headers=bob)
    ids = [r["id"] for r in client.get(f"{API}/admin/reports?status=open", headers=admin).json()["items"]]

    dismissed = client.post(f"{API}/admin/reports/bulk", json={"ids": ids[:1] + [999999], "action": "dismiss"}, headers=admin).json()
    removed = client.post(f"{API}/admin/reports/bulk", json={"ids": ids, "action": "remove"}, headers=admin).json()

    assert dismissed == {"done": 1, "skipped": 1}
    assert removed == {"done": 2, "skipped": 1}  # the first one was already dismissed
    assert client.get(f"{API}/admin/reports?status=open", headers=admin).json()["total"] == 0
    survivors = [p for p in places if client.get(f"{API}/locations/{p}").status_code == 200]
    assert len(survivors) == 1


def test_bulk_place_actions_and_the_limit(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    places = [new_place(client, alice, name=f"Place {i}") for i in range(3)]

    assert client.post(f"{API}/admin/places/bulk", json={"ids": places, "action": "hide"}, headers=admin).json() == {"done": 3, "skipped": 0}
    assert pins(client) == []
    assert client.post(f"{API}/admin/places/bulk", json={"ids": places[:2], "action": "unhide"}, headers=admin).json()["done"] == 2
    assert len(pins(client)) == 2
    assert client.post(f"{API}/admin/places/bulk", json={"ids": places + [999999], "action": "delete"}, headers=admin).json() == {"done": 3, "skipped": 1}
    assert client.get(f"{API}/admin/places", headers=admin).json()["total"] == 0

    too_many = list(range(1, 102))
    assert client.post(f"{API}/admin/places/bulk", json={"ids": too_many, "action": "hide"}, headers=admin).status_code == 422
    assert client.post(f"{API}/admin/places/bulk", json={"ids": [], "action": "hide"}, headers=admin).status_code == 422
    assert client.post(f"{API}/admin/places/bulk", json={"ids": [1], "action": "explode"}, headers=admin).status_code == 422


def test_every_bulk_item_gets_its_own_audit_row(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    places = [new_place(client, alice, name=f"Place {i}") for i in range(3)]
    client.post(f"{API}/admin/places/bulk", json={"ids": places, "action": "hide"}, headers=admin)

    log = client.get(f"{API}/admin/audit?action=place_hidden", headers=admin).json()

    assert log["total"] == 3


# ---------- site settings, banner and the sign-ups switch ----------


def test_the_banner_is_public_and_can_be_changed_and_removed(client, admin):
    assert client.get(f"{API}/config").json()["banner_text"] == ""

    reply = client.put(f"{API}/admin/settings", json={"banner_text": "  Maintenance at 10 pm  ", "banner_level": "warning"}, headers=admin)
    assert reply.status_code == 200
    config = client.get(f"{API}/config").json()
    assert config["banner_text"] == "Maintenance at 10 pm" and config["banner_level"] == "warning"

    client.put(f"{API}/admin/settings", json={"banner_text": ""}, headers=admin)
    assert client.get(f"{API}/config").json()["banner_text"] == ""
    assert client.put(f"{API}/admin/settings", json={"banner_level": "alarm"}, headers=admin).status_code == 422
    assert client.put(f"{API}/admin/settings", json={"banner_text": "x" * 281}, headers=admin).status_code == 422


def test_the_signups_switch_beats_the_environment_and_can_go_back(client, admin, monkeypatch):
    body = {"email": "new@pinpoint.com", "password": "password123"}
    monkeypatch.setenv("SIGNUPS", "open")

    client.put(f"{API}/admin/settings", json={"signups": "closed"}, headers=admin)
    assert client.get(f"{API}/config").json()["signups_open"] is False
    assert client.post(f"{API}/auth/signup", json=body).status_code == 403
    assert client.get(f"{API}/admin/settings", headers=admin).json()["signups"] == "closed"

    client.put(f"{API}/admin/settings", json={"signups": "open"}, headers=admin)
    monkeypatch.setenv("SIGNUPS", "closed")  # the stored switch still wins
    assert client.post(f"{API}/auth/signup", json=body).status_code == 201

    client.put(f"{API}/admin/settings", json={"signups": "default"}, headers=admin)
    assert client.get(f"{API}/config").json()["signups_open"] is False  # back to the environment
    settings = client.get(f"{API}/admin/settings", headers=admin).json()
    assert settings["signups"] == "default" and settings["signups_default_open"] is False


def test_settings_changes_are_audited(client, admin):
    client.put(f"{API}/admin/settings", json={"banner_text": "Hello", "signups": "closed"}, headers=admin)

    log = client.get(f"{API}/admin/audit?action=settings_changed", headers=admin).json()

    assert log["total"] == 1 and "signups=closed" in log["items"][0]["detail"]


# ---------- CSV export ----------


def read_csv(reply):
    assert reply.headers["content-type"].startswith("text/csv")
    assert "attachment" in reply.headers["content-disposition"]
    return list(csv.reader(io.StringIO(reply.content.decode("utf-8-sig"))))


def test_exports_have_the_right_columns_and_no_secrets(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    map_id = new_map(client, alice, "public", "Open map")
    new_place(client, alice, map_id, "Qila")

    users = read_csv(client.get(f"{API}/admin/export/users.csv", headers=admin))
    places = read_csv(client.get(f"{API}/admin/export/places.csv", headers=admin))
    reports = read_csv(client.get(f"{API}/admin/export/reports.csv", headers=admin))
    audit = read_csv(client.get(f"{API}/admin/export/audit.csv", headers=admin))

    assert users[0][:3] == ["id", "email", "username"] and len(users) == 3
    assert "password" not in " ".join(users[0]).lower() and "hash" not in " ".join(users[0]).lower()
    assert places[1][1] == "Qila" and reports == [["id", "place_name", "map_title", "kind", "note", "status", "reporter", "created_at"]]
    assert "export_downloaded" in [row[3] for row in audit[1:]]  # the earlier exports were recorded
    raw = client.get(f"{API}/admin/export/users.csv", headers=admin).text
    assert "argon2" not in raw  # no password hash text
    assert client.get(f"{API}/admin/export/secrets.csv", headers=admin).status_code == 422


def test_export_cells_cannot_run_as_spreadsheet_formulas(client, admin, make_user):
    alice = make_user("alice@pinpoint.com", username="alice")
    map_id = new_map(client, alice, "public", "Open map")
    new_place(client, alice, map_id, "=HYPERLINK(\"http://evil.example\",\"click\")")
    new_place(client, alice, map_id, "+1+1")

    places = read_csv(client.get(f"{API}/admin/export/places.csv", headers=admin))

    names = [row[1] for row in places[1:]]
    assert all(not n.startswith(("=", "+", "-", "@")) for n in names)
    assert any(n.startswith("'=HYPERLINK") for n in names) and "'+1+1" in names


def test_an_export_is_recorded(client, admin):
    client.get(f"{API}/admin/export/users.csv", headers=admin)

    log = client.get(f"{API}/admin/audit?action=export_downloaded", headers=admin).json()

    assert log["total"] == 1 and log["items"][0]["detail"].startswith("users: ")
