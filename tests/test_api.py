import pytest
from fastapi.testclient import TestClient

from app import main
from app.wallet import Billetera


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(main, "billetera", Billetera())
    return TestClient(main.app)


def test_health(cliente):
    respuesta = cliente.get("/health")

    assert respuesta.status_code == 200
    assert respuesta.json()["status"] == "ok"


def test_metricas_registran_las_solicitudes(cliente):
    cliente.get("/wallets/cliente-001")

    respuesta = cliente.get("/metrics")

    assert respuesta.status_code == 200
    assert 'http_requests_total{handler="/wallets/{billetera_id}"' in respuesta.text


def test_consultar_saldo(cliente):
    respuesta = cliente.get("/wallets/cliente-001")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"billetera": "cliente-001", "saldo": 150_000}


def test_consultar_billetera_inexistente(cliente):
    assert cliente.get("/wallets/no-existe").status_code == 404


def test_pago_aprobado(cliente):
    respuesta = cliente.post(
        "/payments",
        json={"origen": "cliente-001", "destino": "comercio-001", "monto": 50_000},
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["saldos"] == {"cliente-001": 100_000, "comercio-001": 50_000}


def test_pago_sin_saldo_devuelve_400(cliente):
    respuesta = cliente.post(
        "/payments",
        json={"origen": "cliente-002", "destino": "comercio-001", "monto": 30_000},
    )

    assert respuesta.status_code == 400
    assert respuesta.json()["detail"] == "Saldo insuficiente"


def test_pago_a_comercio_inexistente_devuelve_404(cliente):
    respuesta = cliente.post(
        "/payments",
        json={"origen": "cliente-001", "destino": "no-existe", "monto": 1_000},
    )

    assert respuesta.status_code == 404


def test_pago_sin_campos_devuelve_422(cliente):
    assert cliente.post("/payments", json={"origen": "cliente-001"}).status_code == 422


def test_pago_con_monto_cero_devuelve_400(cliente):
    respuesta = cliente.post(
        "/payments",
        json={"origen": "cliente-001", "destino": "comercio-001", "monto": 0},
    )

    assert respuesta.status_code == 400
    assert respuesta.json()["detail"] == "El monto debe ser mayor que cero"
