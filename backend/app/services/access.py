"""Who may see what. Every route uses these, so the visibility rule lives in one place.

A private map, and every place in it, is invisible (404) to everyone except the owner and the
emails it is shared with. A flat place (no map) follows its own visibility.
A map or place an admin has hidden is invisible to everyone except admins, whoever owns it.
"""
from typing import Optional

from app.core.roles import has_admin_role
from app.models.location import Location
from app.models.map import Map
from app.models.user import User


def is_admin(user: Optional[User]) -> bool:
    return user is not None and has_admin_role(user)


def is_hidden_location(location: Location) -> bool:
    """Hidden itself, or on a hidden map."""
    return location.hidden_at is not None or (location.map is not None and location.map.hidden_at is not None)


def visible_places(map_: Map, user: Optional[User]) -> list[Location]:
    """The places of a map that this viewer may see (hidden ones are left out unless the viewer is an admin)."""
    if is_admin(user):
        return list(map_.locations)
    return [p for p in map_.locations if p.hidden_at is None]


def can_view_map(map_: Map, user: Optional[User]) -> bool:
    if map_.hidden_at is not None and not is_admin(user):
        return False
    if map_.visibility == "public":
        return True
    if user is None:
        return False
    if map_.owner_id == user.id:
        return True
    email = user.email.strip().lower()
    return any(share.email == email for share in map_.shares)


def can_view_location(location: Location, user: Optional[User]) -> bool:
    if location.hidden_at is not None and not is_admin(user):
        return False
    if location.map is not None:
        return can_view_map(location.map, user)
    if location.visibility == "public":
        return True
    return user is not None and location.owner_id == user.id
