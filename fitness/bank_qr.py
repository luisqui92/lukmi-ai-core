"""Admin-confirmed reusable bank QR. Does not create or verify bank transactions."""
import base64
import binascii
import struct
from pydantic import BaseModel, Field, ConfigDict
from fitness.business import BusinessError, now

class BankQR(BaseModel):
    model_config=ConfigDict(extra="forbid")
    png:str=Field(default="",max_length=350000)
    beneficiary:str=Field(default="",max_length=100)
    confirmed:bool=False

def save_qr(service,body):
    if not body.png:
        with service.connection() as c:c.execute("DELETE FROM bank_qr WHERE id=1")
        return {"configured":False,"beneficiary":""}
    if not body.confirmed or not body.beneficiary.strip():
        raise BusinessError("Confirma que el QR pertenece a la cuenta del gimnasio")
    try:raw=base64.b64decode(body.png,validate=True)
    except (ValueError,binascii.Error):raise BusinessError("PNG inválido") from None
    if not 33<=len(raw)<=250000 or raw[:16]!=b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR":
        raise BusinessError("Solo imagen PNG de hasta 250 KB")
    width,height=struct.unpack(">II",raw[16:24])
    if not 100<=width<=1024 or not 100<=height<=1024:
        raise BusinessError("Dimensiones PNG inválidas")
    if raw[-12:]!=b"\x00\x00\x00\x00IEND\xaeB\x60\x82":
        raise BusinessError("PNG incompleto")
    with service.connection() as c:
        c.execute("""INSERT INTO bank_qr VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE
            SET png=excluded.png,beneficiary=excluded.beneficiary,updated=excluded.updated""",
            (raw,body.beneficiary.strip(),now()))
    return {"configured":True,"beneficiary":body.beneficiary.strip()}

def read_qr(service,*,include_image=False):
    with service.connection() as c:
        row=c.execute("SELECT png,beneficiary FROM bank_qr WHERE id=1").fetchone()
    if not row:return {"configured":False,"beneficiary":""}
    result={"configured":True,"beneficiary":row["beneficiary"]}
    if include_image:result["png"]=base64.b64encode(row["png"]).decode("ascii")
    return result
