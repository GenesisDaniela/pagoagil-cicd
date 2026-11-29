# PagoÁgil CI/CD

Laboratorio de la unidad 2 de Fundamentos de DevOps. Implementamos el pipeline que propusimos en la Actividad 2 para PagoÁgil, una billetera digital con cobro por QR para pequeños comercios.

**Equipo:** Daniela Juliana Sánchez Bayona y Génesis Daniela Vargas Jáuregui.

## La aplicación

Una API en FastAPI con tres endpoints:

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/health` | Estado del servicio |
| GET | `/wallets/{id}` | Saldo de una billetera |
| POST | `/payments` | Pago de un cliente a un comercio |

Los pagos se rechazan si el monto es menor o igual a cero o si no hay saldo suficiente. En el diseño los saldos viven en Cloud SQL; para este laboratorio se guardan en memoria.

## Correrlo localmente

```bash
git clone https://github.com/GenesisDaniela/pagoagil-cicd.git
cd pagoagil-cicd
```

Con Python 3.12:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
ruff check .
pytest
uvicorn app.main:app --port 8080
```

Con Docker:

```bash
docker build -t pagoagil .
docker run --rm -p 8080:8080 pagoagil
```

La documentación de la API queda en http://localhost:8080/docs.

## Integración continua

El CI ([ci.yml](.github/workflows/ci.yml)) corre en cada pull request hacia `main` y en cada push a `main`. Tiene dos jobs en paralelo:

**Calidad y pruebas**
1. Checkout del código.
2. Instalación de dependencias con Python 3.12.
3. Ruff para errores y formato.
4. Pytest con cobertura mínima del 70 %.
5. Análisis en SonarCloud.

**Seguridad**
1. Trivy revisa dependencias, Dockerfile y secretos.
2. Se construye la imagen Docker.
3. Trivy revisa la imagen y el pipeline falla si hay una vulnerabilidad crítica con solución.

Aparte, [CodeQL](.github/workflows/codeql.yml) analiza el código en cada pull request y cada semana, y [Dependabot](.github/dependabot.yml) propone actualizaciones de librerías, de la imagen base y de las acciones.

`main` está protegida: no se puede hacer merge sin una aprobación y sin los checks en verde.

## Entrega continua

El CD está definido pero no está activo.

En [cd.yml](.github/workflows/cd.yml), con GitHub Actions como en el diseño:
- Al hacer merge a `main`: se construye la imagen una sola vez, se etiqueta con el commit, se escanea con Trivy, se publica en Artifact Registry y se despliega en Cloud Run staging.
- Al crear un tag `vX.Y.Z`: la misma imagen se despliega en Cloud Run producción y se publica el release.

Producción solo cambia cuando alguien crea el tag, por eso es entrega continua y no despliegue continuo. La autenticación con Google Cloud usa Workload Identity Federation, sin llaves en el repositorio.

El [Jenkinsfile](Jenkinsfile) define el mismo flujo para Jenkins. Así el despliegue no depende de GitHub y se puede llevar a servidores propios si hace falta.

| Stage | Qué hace | Por qué |
|---|---|---|
| Clonar repositorio | Descarga el código del commit | Cada ejecución parte de lo que está versionado en Git |
| Pruebas | Ruff y Pytest en un contenedor con Python 3.12 | No se publica una imagen sin validar, y el contenedor da el mismo entorno que el CI |
| Construir imagen Docker | Crea la imagen etiquetada con el commit | Cada versión queda identificada y no se sobrescribe |
| Escanear imagen con Trivy | Guarda el reporte y falla si hay vulnerabilidades críticas | Ninguna imagen vulnerable llega al registro |
| Publicar en el registro | Sube la imagen con credenciales guardadas en Jenkins | Las credenciales no quedan en el código |

El pipeline tiene un límite de 15 minutos, que es la meta de tiempo de despliegue del diseño.

Para activarlo se crean los secretos `GCP_PROJECT_ID`, `WIF_PROVIDER` y `WIF_SERVICE_ACCOUNT` y la variable `CD_ENABLED=true`.

## Herramientas

| Etapa | Herramienta | Para qué |
|---|---|---|
| Code | GitHub y pull requests | Todo cambio entra por PR con revisión |
| Build | GitHub Actions | Corre el CI y el CD sin servidores propios |
| Build | Ruff | Errores, estilo y reglas de seguridad en Python |
| Build | Docker | La misma imagen en local, staging y producción |
| Test | Pytest, pytest-cov y TestClient | Pruebas de la lógica y de los endpoints, cobertura mínima del 70 % |
| Calidad | SonarCloud | Calidad, cobertura y deuda técnica en un tablero |
| Seguridad | Trivy | Vulnerabilidades en dependencias e imagen |
| Seguridad | CodeQL | Análisis de seguridad del código |
| Seguridad | Dependabot | Actualización de dependencias |
| Release | Git tags y GitHub Releases | Versiones trazables |
| Deploy | Artifact Registry y Cloud Run | Imágenes versionadas y despliegue sin servidores |

## Cambios frente al diseño

| Cambio | Motivo |
|---|---|
| Agregamos SonarCloud | Ruff revisa el código línea por línea y CodeQL busca vulnerabilidades, pero ninguno muestra cómo evoluciona la calidad. SonarCloud aplica un quality gate al código nuevo de cada pull request y deja visibles la cobertura, la duplicación y la deuda técnica para todo el equipo. |
| Agregamos Trivy | En el diseño el pipeline debía fallar ante vulnerabilidades críticas, pero Dependabot solo avisa y no revisa la imagen. |
| Agregamos un Jenkinsfile | Deja el CD definido de forma portable, sin depender de GitHub. Si por requisitos del sector financiero PagoÁgil necesita desplegar desde servidores propios, el pipeline ya está listo. Mientras tanto seguimos con GitHub Actions, que no requiere administrar servidores. |
