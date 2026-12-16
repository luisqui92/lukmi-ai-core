"""Tenant-local reception facts, editable by an authenticated administrator."""
from pydantic import BaseModel, Field, ConfigDict
from fitness.business import now

class ReceptionInfo(BaseModel):
    model_config=ConfigDict(extra="forbid")
    name:str=Field(default="",max_length=100)
    hours:str=Field(default="",max_length=700)
    location:str=Field(default="",max_length=400)
    services:str=Field(default="",max_length=700)
    requirements:str=Field(default="",max_length=700)
    payment:str=Field(default="",max_length=400)

def get_info(service):
    with service.connection() as c:
        row=c.execute("SELECT name,hours,location,services,requirements,payment FROM reception_info WHERE id=1").fetchone()
    return ReceptionInfo(**dict(row) if row else {}).model_dump()

def save_info(service,body):
    data={k:v.strip() for k,v in body.model_dump().items()}
    with service.connection() as c:
        c.execute("""INSERT INTO reception_info(id,name,hours,location,services,requirements,payment,updated)
            VALUES(1,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,hours=excluded.hours,
            location=excluded.location,services=excluded.services,requirements=excluded.requirements,
            payment=excluded.payment,updated=excluded.updated""",(*data.values(),now()))
    return data
