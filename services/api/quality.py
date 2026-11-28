"""Read-only data quality audits for source records and reviewed canonical links."""
from __future__ import annotations
import json
from collections import defaultdict
from datetime import datetime

KNOWN_STATUSES = {"NS","TBD","1H","HT","2H","ET","BT","P","FT","AET","PEN","SUSP","INT","PST","CANC","ABD","AWD","WO","LIVE"}

def _issue(out, severity, code, message, row):
    out.append({"severity":severity,"code":code,"message":message,
                "source":row["source"],"entity_type":row["entity_type"],
                "external_id":row["external_id"],"canonical_entity_id":row.get("canonical_entity_id")})

def audit_records(records):
    """Return deterministic, read-only findings. Input rows need payload_json."""
    findings=[]
    linked=defaultdict(list)
    for row in records:
        try:
            payload=json.loads(row.get("payload_json") or "{}")
            if not isinstance(payload,dict): raise ValueError("payload is not an object")
        except (TypeError,ValueError,json.JSONDecodeError):
            _issue(findings,"error","invalid_payload","Stored payload is not valid JSON object",row)
            continue
        if not payload:
            _issue(findings,"warning","empty_payload","Source record has an empty payload",row)
        if row.get("canonical_entity_id"):
            linked[(row["entity_type"],row["canonical_entity_id"])].append((row,payload))
        if row["entity_type"] in {"fixture","match"}:
            status=str(payload.get("status") or payload.get("fixture",{}).get("status",{}).get("short") or "").upper()
            if status and status not in KNOWN_STATUSES:
                _issue(findings,"warning","unknown_match_status",f"Unrecognized match status: {status}",row)
            home=payload.get("home_score",payload.get("goals",{}).get("home") if isinstance(payload.get("goals"),dict) else None)
            away=payload.get("away_score",payload.get("goals",{}).get("away") if isinstance(payload.get("goals"),dict) else None)
            for side,value in (("home",home),("away",away)):
                if value is not None and (not isinstance(value,int) or isinstance(value,bool) or value < 0):
                    _issue(findings,"error","invalid_score",f"{side} score must be a non-negative integer or null",row)
            if (home is None) != (away is None):
                _issue(findings,"warning","incomplete_score","Only one side of the score is populated",row)
        if row["entity_type"] in {"team","player","league"}:
            name=payload.get("name") or payload.get("display_name")
            if name is not None and (not isinstance(name,str) or not name.strip()):
                _issue(findings,"warning","invalid_name","Entity name is blank or not text",row)
    # Cross-source comparison only for explicitly linked records; no automatic merge.
    for (etype,cid),items in linked.items():
        if etype not in {"fixture","match"} or len(items)<2: continue
        values=[]
        for row,payload in items:
            goals=payload.get("goals") if isinstance(payload.get("goals"),dict) else {}
            h=payload.get("home_score",goals.get("home")); a=payload.get("away_score",goals.get("away"))
            if h is not None and a is not None: values.append((row,h,a))
        if len({(h,a) for _,h,a in values})>1:
            for row,_,_ in values:
                _issue(findings,"error","cross_source_score_conflict",
                       "Explicitly linked sources disagree on the fixture score",row)
    findings.sort(key=lambda x:(x["severity"],x["code"],x["source"],x["entity_type"],x["external_id"]))
    return {"records_audited":len(records),"issue_count":len(findings),
            "error_count":sum(x["severity"]=="error" for x in findings),
            "warning_count":sum(x["severity"]=="warning" for x in findings),
            "findings":findings}

def audit_store(store):
    with store._connect() as db:
        rows=[dict(r) for r in db.execute("""SELECT source,entity_type,external_id,canonical_entity_id,payload_json
          FROM source_record ORDER BY source,entity_type,external_id""").fetchall()]
    return audit_records(rows)
