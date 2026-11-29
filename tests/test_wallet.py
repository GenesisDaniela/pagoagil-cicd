import pytest

from app.wallet import Billetera, BilleteraNoEncontrada, PagoInvalido


@pytest.fixture
def billetera():
    return Billetera({"cliente": 50_000, "comercio": 0})


def test_pago_descuenta_al_cliente_y_abona_al_comercio(billetera):
    saldos = billetera.pagar("cliente", "comercio", 20_000)

    assert saldos == {"cliente": 30_000, "comercio": 20_000}


def test_pago_sin_saldo_suficiente_no_mueve_dinero(billetera):
    with pytest.raises(PagoInvalido, match="Saldo insuficiente"):
        billetera.pagar("cliente", "comercio", 60_000)

    assert billetera.saldo("cliente") == 50_000
    assert billetera.saldo("comercio") == 0


def test_pago_con_monto_negativo_se_rechaza(billetera):
    with pytest.raises(PagoInvalido):
        billetera.pagar("cliente", "comercio", -100)


def test_pago_a_la_misma_billetera_se_rechaza(billetera):
    with pytest.raises(PagoInvalido):
        billetera.pagar("cliente", "cliente", 1_000)


def test_billetera_inexistente(billetera):
    with pytest.raises(BilleteraNoEncontrada):
        billetera.saldo("no-existe")
