import os

from fastapi import FastAPI, HTTPException
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

from app.wallet import Billetera, BilleteraNoEncontrada, PagoInvalido

app = FastAPI(title="PagoÁgil", version="1.0.0")
billetera = Billetera()

Instrumentator(excluded_handlers=["/health", "/metrics"]).instrument(app).expose(
    app, include_in_schema=False
)


class Pago(BaseModel):
    origen: str = Field(min_length=1)
    destino: str = Field(min_length=1)
    monto: int


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "pagoagil",
        "version": os.getenv("K_REVISION", "local"),
    }


@app.get("/wallets/{billetera_id}", responses={404: {"description": "Billetera no encontrada"}})
def consultar_saldo(billetera_id: str) -> dict[str, str | int]:
    try:
        return {"billetera": billetera_id, "saldo": billetera.saldo(billetera_id)}
    except BilleteraNoEncontrada:
        raise HTTPException(status_code=404, detail="Billetera no encontrada") from None


@app.post(
    "/payments",
    responses={
        400: {"description": "Monto inválido o saldo insuficiente"},
        404: {"description": "Billetera no encontrada"},
    },
)
def pagar(pago: Pago) -> dict[str, object]:
    try:
        saldos = billetera.pagar(pago.origen, pago.destino, pago.monto)
    except BilleteraNoEncontrada:
        raise HTTPException(status_code=404, detail="Billetera no encontrada") from None
    except PagoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return {"estado": "aprobado", "monto": pago.monto, "saldos": saldos}
