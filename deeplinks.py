"""Deep-link builders for the ride/delivery apps.

These produce *universal links* that open the target app pre-filled. The user
taps once in the app to place the order — Figaro never places it directly (no
public API exists for personal ride/food ordering; see README).

Rides (Uber/Lyft) support full lat/lng prefill. Food (DoorDash/Uber Eats) has
no public "prefilled saved order" link, so we open a search/store view scoped
to the item + location; the user picks and confirms in-app.
"""

from __future__ import annotations

import urllib.parse


def uber_ride(
    pickup_lat: float,
    pickup_lng: float,
    drop_lat: float,
    drop_lng: float,
    drop_label: str = "Destination",
) -> str:
    params = {
        "action": "setPickup",
        "pickup[latitude]": pickup_lat,
        "pickup[longitude]": pickup_lng,
        "dropoff[latitude]": drop_lat,
        "dropoff[longitude]": drop_lng,
        "dropoff[nickname]": drop_label,
    }
    return "https://m.uber.com/ul/?" + urllib.parse.urlencode(params)


def lyft_ride(
    pickup_lat: float,
    pickup_lng: float,
    drop_lat: float,
    drop_lng: float,
) -> str:
    params = {
        "id": "lyft",
        "pickup[latitude]": pickup_lat,
        "pickup[longitude]": pickup_lng,
        "destination[latitude]": drop_lat,
        "destination[longitude]": drop_lng,
    }
    return "https://lyft.com/ride?" + urllib.parse.urlencode(params)


def doordash_search(query: str, lat: float | None = None, lng: float | None = None) -> str:
    # DoorDash has no public prefilled-order link; deep-link to a scoped search.
    params = {"query": query}
    if lat is not None and lng is not None:
        params["lat"] = lat
        params["lng"] = lng
    return "https://www.doordash.com/search/store/" + urllib.parse.quote(query) + "/?" + urllib.parse.urlencode(params)


def ubereats_search(query: str) -> str:
    return "https://www.ubereats.com/search?" + urllib.parse.urlencode({"q": query})
