# PagoÁgil CI/CD

Laboratorio de la unidad 2 de Fundamentos de DevOps. Implementamos el pipeline que propusimos en la Actividad 2 para PagoÁgil, una billetera digital con cobro por QR para pequeños comercios.

**Equipo:** Daniela Juliana Sánchez Bayona y Génesis Daniela Vargas Jáuregui.

## La aplicación

Una API en FastAPI con estos endpoints:

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/health` | Estado del servicio |
| GET | `/wallets/{id}` | Saldo de una billetera |
| POST | `/payments` | Pago de un cliente a un comercio |
| GET | `/metrics` | Métricas para Prometheus: solicitudes por estado y latencia |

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
En Windows, el entorno se activa con `.venv\Scripts\Activate.ps1` en lugar de `source .venv/bin/activate`.

Con Docker:

```bash
docker build -t pagoagil .
docker run --rm -p 8080:8080 pagoagil
```

La documentación de la API queda en http://localhost:8080/docs.

## Integración continua

El CI ([ci.yml](.github/workflows/ci.yml)) corre en cada pull request hacia `main` y en cada push a `main`. Tiene tres jobs en paralelo y uno final:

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

**Seguridad (Snyk)**
1. Snyk revisa las dependencias y el pipeline falla si hay una vulnerabilidad alta o crítica.
2. Snyk revisa la imagen y sugiere una imagen base más segura.
3. Los resultados quedan en la pestaña Security y en el panel de Snyk.

**Publicar imagen firmada** (solo en `main`)
1. Se publica la imagen en GitHub Container Registry con el commit como etiqueta.
2. Syft genera el SBOM.
3. cosign firma la imagen y le adjunta el SBOM, sin llaves guardadas.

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
| Seguridad | Snyk | Vulnerabilidades en dependencias e imagen, con recomendaciones |
| Seguridad | Syft y cosign | SBOM y firma de la imagen |
| Seguridad | CodeQL | Análisis de seguridad del código |
| Seguridad | Dependabot | Actualización de dependencias |
| Release | Git tags y GitHub Releases | Versiones trazables |
| Release | GitHub Container Registry | Registro de imágenes junto al código |
| Deploy | Artifact Registry y Cloud Run | Imágenes versionadas y despliegue sin servidores |

## Cambios frente al diseño

| Cambio | Motivo |
|---|---|
| Agregamos SonarCloud | Ruff revisa el código línea por línea y CodeQL busca vulnerabilidades, pero ninguno muestra cómo evoluciona la calidad. SonarCloud aplica un quality gate al código nuevo de cada pull request y deja visibles la cobertura, la duplicación y la deuda técnica para todo el equipo. |
| Agregamos Trivy | En el diseño el pipeline debía fallar ante vulnerabilidades críticas, pero Dependabot solo avisa y no revisa la imagen. |
| Agregamos un Jenkinsfile | Deja el CD definido de forma portable, sin depender de GitHub. Si por requisitos del sector financiero PagoÁgil necesita desplegar desde servidores propios, el pipeline ya está listo. Mientras tanto seguimos con GitHub Actions, que no requiere administrar servidores. |

## Cómo trabajamos

Para desarrollar el laboratorio utilizamos GitHub como herramienta de control de versiones y colaboración. Los cambios se realizan en ramas independientes para evitar modificar directamente la rama principal (`main`).

El flujo de trabajo del equipo es el siguiente:

1. **Crear una rama:** cada integrante crea una rama para desarrollar una funcionalidad o realizar una tarea específica.
2. **Realizar los cambios:** se implementan los cambios y se ejecutan pruebas locales antes de subirlos al repositorio.
3. **Crear un Pull Request:** se solicita integrar los cambios a `main` mediante un Pull Request.
4. **Ejecutar el CI:** GitHub Actions ejecuta automáticamente las validaciones de calidad, pruebas, cobertura y seguridad.
5. **Revisar y aprobar:** otro integrante revisa los cambios y aprueba el Pull Request.
6. **Realizar el merge:** cuando se cumplen las aprobaciones y los checks están en verde, se permite integrar los cambios a `main`.

Este flujo permite mantener un historial de cambios, detectar errores antes de integrar código y garantizar que la rama principal conserve una versión validada del proyecto.

## Evidencias

A continuación, se presentan las evidencias de la implementación y ejecución del pipeline CI/CD.

### 1. Pull Request con validaciones exitosas

Se evidencia la integración de cambios mediante un Pull Request aprobado y con todas las validaciones automáticas exitosas.

![Pull Request con checks exitosos](docs/evidencias/01-pr-checks.png)

### 2. Ejecución de los jobs del CI

Se muestra la ejecución de los dos jobs del pipeline de integración continua: Calidad y pruebas, y Seguridad (Trivy).

![Jobs del pipeline CI](docs/evidencias/02-ci-jobs.png)

### 3. Pruebas y cobertura

Evidencia de la ejecución de las pruebas automatizadas con Pytest y el porcentaje de cobertura obtenido.

![Pruebas y cobertura](docs/evidencias/03-pytest-cobertura.png)

### 4. Análisis de seguridad con Trivy

Se evidencia el análisis de seguridad de las dependencias, la configuración y la imagen Docker mediante Trivy.

![Análisis de seguridad con Trivy](docs/evidencias/04-trivy.png)

### 5. Análisis de calidad con SonarCloud

Se presentan las evidencias del análisis estático de código realizado mediante SonarCloud, donde se pueden consultar los indicadores de calidad, confiabilidad, seguridad y mantenibilidad del proyecto.

**Enlace al proyecto:** [Consultar proyecto en SonarCloud](https://sonarcloud.io/project/overview?id=GenesisDaniela_pagoagil-cicd)

![Dashboard general de SonarCloud](docs/evidencias/05-sonarcloud-1.png)

### 6. Protección de la rama principal

Se muestran las reglas de protección configuradas para la rama `main`, incluyendo los requisitos de aprobación de Pull Requests y las validaciones necesarias antes de permitir la integración.

![Protección de la rama main - configuración general](docs/evidencias/06-proteccion-main-1.png)

![Protección de la rama main - requisitos de aprobación](docs/evidencias/06-proteccion-main-2.png)

### 7. Restricción de merge por falta de aprobación

Se evidencia cómo GitHub bloquea la integración de un Pull Request cuando todavía no cuenta con la aprobación requerida.

![Pull Request bloqueado por falta de aprobación](docs/evidencias/07-review-required.png)

### 8. Aprobación de Pull Request

Se evidencia la revisión y aprobación de los cambios por parte de otro integrante del equipo.

![Aprobación del Pull Request](docs/evidencias/08-aprobacion.png)

### 9. Entrega continua definida pero desactivada

Se muestra la ejecución del workflow de CD con estado `Skipped`, debido a que el despliegue está definido, pero permanece desactivado para este laboratorio.

![Workflow CD omitido](docs/evidencias/09-cd-skipped.png)

### 10. Detección de errores de formato en el CI

Se evidencia cómo GitHub Actions detecta un error de formato mediante Ruff y marca el pipeline como fallido. Esto demuestra que el CI identifica cambios que no cumplen las validaciones de calidad antes de su integración a la rama principal.

![Pipeline fallido por errores de formato](docs/evidencias/10-ci-failed-ruff.png)