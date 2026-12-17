"""Synthetic tax ledger for a spoken demonstration; never a real payment."""
from fitness.city_knowledge import norm

class TaxDemo:
    def __init__(self):
        self.open=False
        self.selected=[]
    def run(self,action):
        notice="Simulación con datos ficticios; no es una deuda real y no se realiza ningún cobro."
        if action=="begin":
            self.open=True
            self.selected=[]
            return {"status":"demo","notice":notice,"gestiones":[{"gestion":2025,"bs":480},{"gestion":2026,"bs":520}],"total_bs":1000,"next":"Pregunta qué gestión desea seleccionar: 2025, 2026 o ambas."}
        if action=="cancel":
            self.open=False
            self.selected=[]
            return {"status":"cancelled","notice":"Demostración tributaria finalizada."}
        if not self.open:
            return {"status":"not_started","notice":"Ofrece una simulación y espera que el ciudadano la acepte primero."}
        if action in ("2025","2026","both"):
            self.selected=[2025,2026] if action=="both" else [int(action)]
            total=sum({2025:480,2026:520}[y] for y in self.selected)
            return {"status":"selected","notice":notice,"gestiones":self.selected,"total_bs":total,"next":"Pregunta si desea ensayar el pago mediante QR."}
        if action=="qr":
            if not self.selected:
                return {"status":"select_first","notice":notice,"next":"Pregunta qué gestión desea seleccionar."}
            total=sum({2025:480,2026:520}[y] for y in self.selected)
            return {"status":"simulated_proforma","notice":notice,"total_bs":total,"gestiones":self.selected,"reference":"DEMO-COCHA-001","next":"Explica que el siguiente paso real sería generar el QR oficial, escanearlo con la aplicación bancaria y consultar el comprobante. No se generó QR ni se confirmó pago."}
        return {"status":"invalid","notice":notice}
