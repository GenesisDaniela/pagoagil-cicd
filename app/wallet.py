SALDOS_INICIALES = {
    "cliente-001": 150_000,
    "cliente-002": 20_000,
    "comercio-001": 0,
}


class BilleteraNoEncontrada(Exception):
    pass


class PagoInvalido(Exception):
    pass


class Billetera:
    def __init__(self, saldos: dict[str, int] | None = None) -> None:
        self._saldos = dict(saldos if saldos is not None else SALDOS_INICIALES)

    def saldo(self, billetera_id: str) -> int:
        if billetera_id not in self._saldos:
            raise BilleteraNoEncontrada(billetera_id)
        return self._saldos[billetera_id]

    def pagar(self, origen: str, destino: str, monto: int) -> dict[str, int]:
        if monto <= 0:
            raise PagoInvalido("El monto debe ser mayor que cero")
        if origen == destino:
            raise PagoInvalido("El origen y el destino deben ser distintos")

        saldo_origen = self.saldo(origen)
        saldo_destino = self.saldo(destino)

        if saldo_origen < monto:
            raise PagoInvalido("Saldo insuficiente")

        self._saldos[origen] = saldo_origen - monto
        self._saldos[destino] = saldo_destino + monto
        return {origen: self._saldos[origen], destino: self._saldos[destino]}
