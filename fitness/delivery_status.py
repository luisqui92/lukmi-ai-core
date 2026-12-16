"""Minimal delivery diagnostics; no raw message IDs, recipient numbers or content."""
import hashlib

def message_ref(value):
    if not isinstance(value,str) or not 1<=len(value)<=512:return None
    return hashlib.sha256(value.encode()).hexdigest()[:24]

def delivery_statuses(payload,phone_id):
    if not isinstance(payload,dict) or payload.get("object")!="whatsapp_business_account":return
    for entry in payload.get("entry",[])[:50]:
        if not isinstance(entry,dict):continue
        for change in entry.get("changes",[])[:50]:
            if not isinstance(change,dict) or change.get("field")!="messages":continue
            value=change.get("value",{})
            if not isinstance(value,dict) or value.get("metadata",{}).get("phone_number_id")!=phone_id:continue
            for row in value.get("statuses",[])[:100]:
                if not isinstance(row,dict):continue
                ref=message_ref(row.get("id"))
                status=row.get("status")
                if not ref or status not in ("sent","delivered","read","failed"):continue
                errors=row.get("errors",[])
                codes=[e["code"] for e in errors[:8] if isinstance(e,dict) and type(e.get("code")) is int] if isinstance(errors,list) else []
                yield {"ref":ref,"status":status,"codes":codes}
