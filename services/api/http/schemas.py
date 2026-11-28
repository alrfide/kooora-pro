"""Named query/body schemas shared by the versioned domain routers.

Every registered route references one query schema and one body schema here.
The schemas describe the existing API contract precisely where it is stable
and deliberately permissive for already-validated legacy payloads; either way
validation is mandatory and errors are structured.
"""
from __future__ import annotations

from services.api.http.validation import DATE, S

# ---- query schemas -------------------------------------------------------
QF = {
    "empty": S.empty(),
    "pagination": S.obj({
        "limit": S.int().min(1).max(100).default(50).describe("Maximum items to return"),
        "offset": S.int().min(0).default(0),
        "page": S.int().min(1).default(1),
        "q": S.str().max(80),
    }),
    "text": S.obj({"q": S.str().max(80).describe("Case-insensitive search text"),
                   "limit": S.int().min(1).max(100).default(50)}),
    "match_list": S.obj({
        "status": S.str().max(16), "q": S.str().max(80), "league": S.str().max(120),
        "from": S.str().pattern(DATE), "to": S.str().pattern(DATE),
        "page": S.int().min(1).default(1),
        "limit": S.int().min(1).max(250).default(50),
        "date": S.str().pattern(DATE),
    }),
    "calendar": S.obj({
        "from": S.str().pattern(DATE).required().describe("Start date (YYYY-MM-DD)"),
        "to": S.str().pattern(DATE).describe("End date (YYYY-MM-DD)"),
    }, description="Calendar range, at most 62 days"),
    "match_ref": S.obj({"match_id": S.str().max(120), "fixture_id": S.str().max(120),
                        "date": S.str().pattern(DATE), "league": S.str().max(120)}),
    "league_ref": S.obj({"league_id": S.str().max(120), "league": S.str().max(120),
                         "season": S.str().max(20), "limit": S.int().min(1).max(100).default(50)}),
    "player_ref": S.obj({"player_id": S.str().max(120), "q": S.str().max(80),
                         "team_id": S.str().max(120), "limit": S.int().min(1).max(100).default(20)}),
    "transfer": S.obj({"player_id": S.str().max(120), "team_id": S.str().max(120),
                       "league_id": S.str().max(120),
                       "transfer_type": S.enum("transfer", "loan", "free", "unknown").optional(),
                       "limit": S.int().min(1).max(100).default(50)}),
    "compare": S.obj({"ids": S.str().max(300), "players": S.str().max(300),
                      "a": S.str().max(120), "b": S.str().max(120)}),
    "identity": S.obj({"source": S.str().max(60), "entity_type": S.str().max(60),
                       "status": S.str().max(40), "limit": S.int().min(1).max(100).default(50),
                       "external_id": S.str().max(120)}),
    "chat": S.obj({"after": S.int().min(0).default(0), "limit": S.int().min(1).max(100).default(50)}),
    "community_posts": S.obj({"limit": S.int().min(1).max(100).default(30),
                              "team_id": S.str().max(120), "match_id": S.str().max(120)}),
}

# ---- body schemas --------------------------------------------------------
BF = {
    "empty": S.empty("No request body"),
    "login": S.obj({
        "identity": S.str().max(254).optional().describe("Username or email"),
        "username": S.str().max(254).optional(), "email": S.str().max(254).optional(),
        "password": S.str().min(1).max(256).required(),
    }),
    "admin_login": S.obj({"username": S.str().min(1).max(120).required(),
                          "password": S.str().min(1).max(256).required()}),
    "register": S.obj({
        "username": S.str().min(3).max(32).pattern(r"[A-Za-z0-9._-]{3,32}").required(),
        "email": S.str().min(3).max(254).pattern(r"[^@\s]+@[^@\s]+\.[^@\s]+").required(),
        "password": S.str().min(10).max(256).required(),
    }),
    "favorite": S.obj({"entity_type": S.enum("team", "league").required(),
                       "entity_id": S.str().min(1).max(120).required()}),
    "push": S.obj({"endpoint": S.str().min(1).max(2048).optional(),
                   "subscription": S.nested(S.obj({}, allow_unknown=True)).optional(),
                   "subscription_json": S.str().optional()}),
    "preferences": S.obj({name: S.bool().optional() for name in ("goals", "red_cards", "kickoff", "full_time")}),
    "chat_message": S.obj({"content": S.str().min(1).max(1000).required()}),
    "report": S.obj({
        "target_type": S.enum("post", "comment", "chat_message", "user").required(),
        "target_id": S.str().min(1).max(120).required(),
        "reason": S.enum("spam", "harassment", "hate", "impersonation", "misinformation", "other").required(),
        "details": S.str().max(1000).optional(),
    }),
    "target_user": S.obj({"user_id": S.str().max(120).optional(),
                          "username": S.str().max(64).optional()}),
    "post": S.obj({"content": S.str().min(1).max(2000).required(),
                   "team_id": S.str().max(120).optional(),
                   "match_id": S.str().max(120).optional()}),
    "comment": S.obj({"content": S.str().min(1).max(1000).required()}),
    "reaction": S.obj({"reaction": S.enum("love", "fire", "football", "clap").required()}),
    "poll": S.obj({"question": S.str().min(1).max(240).required(),
                   "options": S.list(S.str().min(1).max(80)).min(2).max(6).required(),
                   "team_id": S.str().max(120).optional(),
                   "match_id": S.str().max(120).optional()}),
    "vote": S.obj({"option_index": S.int().min(0).required()}),
    "rating": S.obj({"player_id": S.str().min(1).max(120).required(),
                     "rating": S.int().min(1).max(10).required()}),
    "moderate": S.obj({"action": S.str().min(1).max(60).optional(),
                       "target_type": S.str().max(60).optional(),
                       "target_id": S.str().max(120).optional(),
                       "reason": S.str().max(500).optional()}),
    "transfer_write": S.obj({}, allow_unknown=True, description="Provider transfer payload"),
    "report_write": S.obj({}, allow_unknown=True, description="Editorial report payload"),
    "match_write": S.obj({}, allow_unknown=True, description="Fixture write payload"),
    "event_write": S.obj({}, allow_unknown=True, description="Match event payload"),
    "broadcast_write": S.obj({}, allow_unknown=True, description="Broadcast entry payload"),
    "push_test": S.obj({"username": S.str().max(120).optional()}),
    "identity_link": S.obj({"source": S.str().max(60).optional(),
                            "entity_type": S.str().max(60).optional(),
                            "external_id": S.str().max(120).optional(),
                            "canonical_id": S.str().max(120).optional()}),
    "id_body": S.obj({"id": S.str().min(1).max(120).optional(),
                      "match_id": S.str().max(120).optional(),
                      "event_id": S.str().max(120).optional(),
                      "entry_id": S.str().max(120).optional()}),
}

# Query parameters are optional unless a route explicitly requires one; the
# calendar start date is the only required query field in v1.
for _schema in QF.values():
    for _field in _schema.fields.values():
        _field.required_flag = False
QF["calendar"].fields["from"].required_flag = True


class _Namespace:
    """Attribute access for schema names used by generated domain routers."""

    def __init__(self, values: dict):
        self._values = values

    def __getattr__(self, name: str):
        try:
            return self._values[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def __getitem__(self, name: str):
        return self._values[name]

    def values(self):
        return self._values.values()


QF = _Namespace(QF)
BF = _Namespace(BF)

__all__ = ["QF", "BF"]
