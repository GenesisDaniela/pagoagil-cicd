# PagoÁgil CI/CD

Laboratorios de las unidades 2 y 3 de Fundamentos de DevOps. Implementamos el pipeline que propusimos en la Actividad 2 para PagoÁgil, una billetera digital con cobro por QR para pequeños comercios. En el laboratorio la API cubre la consulta de saldo y los pagos entre billeteras; el cobro por QR no está implementado.

**Equipo:** Daniela Juliana Sánchez Bayona, Génesis Daniela Vargas Jáuregui y Jhon Fredy Prieto Cifuentes.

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

## Flujo CI/CD

```mermaid
flowchart LR
    dev([Desarrollador]) -->|rama + pull request| pr[Pull request a main]

    subgraph CI["CI · GitHub Actions (ci.yml)"]
        direction TB
        calidad["Calidad y pruebas<br/>Ruff · Pytest ≥70 % · SonarCloud"]
        trivy["Seguridad (Trivy)<br/>build + prueba de humo + escaneo"]
        snyk["Seguridad (Snyk)<br/>dependencias + imagen"]
        bandit["Seguridad (Bandit)<br/>SAST Python"]
        codeql["CodeQL<br/>(codeql.yml)"]
    end

    pr --> CI
    CI -->|checks en verde + 1 aprobación| merge[Merge a main]
    merge --> publicar["Publicar imagen firmada<br/>GHCR amd64/arm64 · SBOM Syft · firma cosign"]
    publicar --> ghcr[(GitHub Container Registry)]

    subgraph CD["CD · Jenkins (Jenkinsfile)"]
        direction TB
        version[Elegir versión] --> firma[Verificar firma y SBOM]
        firma --> deploy[Desplegar en kind<br/>imagen fijada por digest]
        deploy --> humo[Prueba de humo /health]
        humo -.->|falla| rollback[Rollback automático]
    end

    ghcr -->|poll de main cada 5 min| CD
    deploy --> k8s[(Kubernetes · kind<br/>2 réplicas)]

    subgraph MON["Monitoreo · kube-prometheus-stack"]
        prom[Prometheus] --> graf[Grafana<br/>dashboard PagoÁgil]
        prom --> am[Alertmanager<br/>4 alertas SLO]
    end

    k8s -->|/metrics cada 15 s| prom
```

Todo cambio entra por pull request. El CI prueba, escanea y, solo en `main`, publica una imagen firmada. Jenkins nunca construye: verifica que la imagen la firmó el CI de este repositorio y la despliega por digest, así lo que corre en Kubernetes es exactamente lo que pasó los controles. Prometheus recolecta las métricas de los pods, Grafana las muestra y Alertmanager avisa cuando se incumple un SLO.

Documentación complementaria:
- [Documento técnico](docs/documento-tecnico.md) ([PDF](docs/documento-tecnico.pdf)): flujo, justificación de herramientas, evidencias y reflexión sobre eficiencia operativa.
- [Informe de seguridad](docs/informe-seguridad.md): resultados de SonarCloud, Snyk, Trivy, Bandit y CodeQL, con recomendaciones.

## Integración continua

El CI ([ci.yml](.github/workflows/ci.yml)) corre en cada pull request hacia `main` y en cada push a `main`. Tiene cuatro jobs en paralelo y uno final:

**Calidad y pruebas**
1. Checkout del código.
2. Instalación de dependencias con Python 3.12.
3. Ruff para errores y formato.
4. Pytest con cobertura mínima del 70 %.
5. Análisis en SonarCloud.

**Seguridad**
1. Trivy revisa dependencias, Dockerfile y secretos.
2. Se construye la imagen Docker.
3. Prueba de humo: se levanta el contenedor y se verifica que `/health` responda.
4. Trivy revisa la imagen y el pipeline falla si hay una vulnerabilidad crítica con solución.

**Seguridad (Snyk)**
1. Snyk revisa las dependencias y el pipeline falla si hay una vulnerabilidad alta o crítica.
2. Snyk revisa la imagen y sugiere una imagen base más segura.
3. Los resultados quedan en la pestaña Security y en el panel de Snyk.

**Seguridad (Bandit)**
1. Bandit analiza el código Python en busca de patrones inseguros.
2. El reporte SARIF se publica en la pestaña Security junto a los de Snyk y CodeQL.
3. El pipeline falla si hay un hallazgo de severidad media o alta.

**Publicar imagen firmada** (solo en `main`)
1. Se publica la imagen para amd64 y arm64 en GitHub Container Registry, con el commit como etiqueta.
2. Syft genera el SBOM.
3. cosign firma la imagen y le adjunta el SBOM, sin llaves guardadas.

Aparte, [CodeQL](.github/workflows/codeql.yml) analiza el código en cada pull request y cada semana, y [Dependabot](.github/dependabot.yml) propone actualizaciones de librerías, de la imagen base y de las acciones.

`main` está protegida: no se puede hacer merge sin una aprobación y sin los checks en verde.

## Entrega continua

### Jenkins hacia Kubernetes

Jenkins corre en Docker junto a un cluster local de kind. Revisa `main` cada 5 minutos y despliega la imagen que publicó el CI. La configuración de Jenkins y el job están en [jenkins/](jenkins), no se hacen a mano.

| Stage | Qué hace | Por qué |
|---|---|---|
| Elegir versión | Toma el último commit de `main`, o el que se indique en `IMAGE_TAG` | Permite volver a una versión anterior a mano |
| Verificar firma y SBOM | cosign comprueba que la imagen la firmó el CI de este repo desde `main` y que trae su SBOM | Una imagen modificada o construida en otro lado no se despliega |
| Desplegar en kind | Aplica los manifiestos de [k8s/](k8s) con la imagen fijada por digest y espera el rollout | El digest no cambia aunque alguien mueva la etiqueta |
| Prueba de humo | Llama a `/health` y revisa que responda la versión nueva | Confirma que quedó corriendo lo que se pidió |

Si el rollout o la prueba de humo fallan, Jenkins vuelve a la versión anterior.

Para levantarlo:

```bash
kind create cluster --config k8s/kind-cluster.yaml
kind get kubeconfig --internal --name pagoagil > jenkins/kubeconfig
echo "JENKINS_ADMIN_PASSWORD=<tu-clave>" > jenkins/.env
docker compose -f jenkins/compose.yaml up -d --build
```

Jenkins queda en http://localhost:8080 con el usuario `admin`, y la API en http://localhost:30080.

### Cloud Run

[cd.yml](.github/workflows/cd.yml) despliega en Cloud Run con GitHub Actions, como en el diseño. Está definido pero no está activo.

- Al hacer merge a `main`: se construye la imagen, se escanea con Trivy, se publica en Artifact Registry y se despliega en Cloud Run staging.
- Al crear un tag `vX.Y.Z`: la misma imagen se despliega en producción y se publica el release.

La autenticación con Google Cloud usa Workload Identity Federation, sin llaves en el repositorio. Para activarlo se crean los secretos `GCP_PROJECT_ID`, `WIF_PROVIDER` y `WIF_SERVICE_ACCOUNT` y la variable `CD_ENABLED=true`.

## Monitoreo

Prometheus, Grafana y Alertmanager corren en el mismo cluster con kube-prometheus-stack. Prometheus lee `/metrics` de cada pod cada 15 segundos, y metrics-server habilita `kubectl top`. Toda la configuración está en [monitoring/](monitoring).

Objetivos de servicio:

| SLO | Meta |
|---|---|
| Disponibilidad | 99.5 % de solicitudes sin error 5xx |
| Errores 5xx | Menos del 0.5 % |
| Latencia p95 | Menos de 500 ms |

El dashboard [pagoagil.json](monitoring/dashboards/pagoagil.json) se carga solo en Grafana y muestra disponibilidad, latencia p50, p95 y p99, errores 5xx, solicitudes fallidas por endpoint, tráfico, instancias, reinicios, CPU y memoria por pod frente a su límite, y estado de los pods.

| Alerta | Cuándo se activa | Severidad |
|---|---|---|
| PagoAgilCaido | Ningún pod responde durante 1 minuto | critical |
| PagoAgilErrores5xx | Más del 0.5 % de errores 5xx durante 5 minutos | critical |
| PagoAgilLatenciaAlta | p95 mayor a 500 ms durante 5 minutos | warning |
| PagoAgilReplicasIncompletas | Menos réplicas disponibles que las deseadas durante 5 minutos | warning |

Para instalarlo:

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/
helm install metrics-server metrics-server/metrics-server --version 3.14.0 -n kube-system -f monitoring/values-metrics-server.yaml
helm install monitoring prometheus-community/kube-prometheus-stack --version 94.4.2 -n monitoring --create-namespace -f monitoring/values-kube-prometheus-stack.yaml --wait
kubectl apply -k monitoring
```

Para entrar a Grafana en http://localhost:3000 con el usuario `admin`:

```bash
kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 -d
kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80
```

Prometheus queda en http://localhost:9090 con `kubectl -n monitoring port-forward svc/monitoring-prometheus 9090:9090`.

## Prueba de carga

[carga.js](k6/carga.js) simula clientes de PagoÁgil con k6: 60 % consultan saldo, 25 % hacen pagos, 10 % consultan una billetera que no existe y 5 % envían un monto inválido. Los dos últimos esperan un 404 y un 400, así que no cuentan como fallas.

| Etapa | Duración | Usuarios |
|---|---|---|
| Calentamiento | 30 s | 0 a 20 |
| Carga normal | 1 min | 20 |
| Subida al pico | 30 s | 20 a 100 |
| Pico sostenido | 2 min | 100 |
| Bajada | 30 s | 100 a 0 |

La prueba falla si se incumple un SLO: más del 0.5 % de solicitudes fallidas o p95 mayor a 500 ms.

```bash
k6 run k6/carga.js
```

Resultado en kind con 2 réplicas: 16 740 solicitudes, pico de 100 solicitudes por segundo, 0 % de fallas y p95 de 4.36 ms. Cada pod usó menos de 0.1 núcleos de CPU, lejos del límite de 0.5. Ninguna alerta se activó. En una segunda corrida, en otro equipo, salieron 16 790 solicitudes y un p95 de 5.27 ms (evidencia 15).

## Herramientas

| Etapa | Herramienta | Para qué |
|---|---|---|
| Code | GitHub y pull requests | Todo cambio entra por PR con revisión |
| Build | GitHub Actions | Corre el CI y el CD sin servidores propios |
| Build | Ruff | Errores, estilo y reglas de seguridad en Python |
| Build | Docker | La misma imagen en local, staging y producción |
| Test | Pytest, pytest-cov y TestClient | Pruebas de la lógica y de los endpoints, cobertura mínima del 70 % |
| Test | k6 | Prueba de carga con los SLO como umbrales |
| Calidad | SonarCloud | Calidad, cobertura y deuda técnica en un tablero |
| Seguridad | Trivy | Vulnerabilidades en dependencias e imagen |
| Seguridad | Snyk | Vulnerabilidades en dependencias e imagen, con recomendaciones |
| Seguridad | Bandit | Análisis estático de seguridad del código Python, con resultados en la pestaña Security |
| Seguridad | Syft y cosign | SBOM y firma de la imagen |
| Seguridad | CodeQL | Análisis de seguridad del código |
| Seguridad | Dependabot | Actualización de dependencias |
| Release | Git tags y GitHub Releases | Versiones trazables |
| Release | GitHub Container Registry | Registro de imágenes junto al código |
| Deploy | Jenkins | CD hacia Kubernetes, con la configuración como código |
| Deploy | Kubernetes con kind | Cluster local con réplicas, chequeos de salud y rollback |
| Deploy | Kustomize | Despliega los manifiestos de `k8s/` con la imagen fijada por digest. Viene integrado en `kubectl` y no necesita plantillas; Helm lo usamos para instalar el stack de monitoreo |
| Monitor | Prometheus, Grafana y Alertmanager | Métricas, dashboard versionado y alertas sobre los SLO |
| Deploy | Artifact Registry y Cloud Run | Imágenes versionadas y despliegue sin servidores |

## Cambios frente al diseño

| Cambio | Motivo |
|---|---|
| Agregamos SonarCloud | Ruff revisa el código línea por línea y CodeQL busca vulnerabilidades, pero ninguno muestra cómo evoluciona la calidad. SonarCloud aplica un quality gate al código nuevo de cada pull request y deja visibles la cobertura, la duplicación y la deuda técnica para todo el equipo. |
| Agregamos Trivy | En el diseño el pipeline debía fallar ante vulnerabilidades críticas, pero Dependabot solo avisa y no revisa la imagen. |
| Jenkins despliega en Kubernetes | GitHub Actions prueba, escanea, firma y publica la imagen; Jenkins solo la despliega. Así el CD puede correr en infraestructura propia, como suele pedirse en el sector financiero, y nunca construye su propia imagen: despliega la misma que pasó por el CI. |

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
### 11. Seguridad (Bandit) y prueba de humo en el CI

Ejecución del CI en el pull request #16: los cuatro jobs en paralelo terminan en verde en 1 min 11 s. Bandit publica su reporte SARIF en la pestaña Security y el job de Trivy levanta el contenedor y verifica `/health` antes de escanearlo. *Publicar imagen firmada* se omite porque solo corre en `main`.

![CI con Bandit en el PR #16](docs/evidencias/16-ci-pr16-bandit.png)

### 12. Despliegue continuo con Jenkins en Kubernetes

Jenkins (`pagoagil-cd`) verifica la firma y el SBOM de la imagen publicada por el CI, la despliega en kind fijada por digest y ejecuta la prueba de humo. La ejecución #1 es el despliegue inicial; la #2 es la remediación del incidente de la sección 16.

![Stage View de Jenkins](docs/evidencias/11-jenkins-stage-view.png)

![Consola de Jenkins: verificación con cosign, rollout y prueba de humo](docs/evidencias/25-jenkins-consola.png)

### 13. Recursos en Kubernetes

El deployment corre 2 réplicas con la imagen fijada por digest, expuesto por un NodePort y protegido por un PodDisruptionBudget. `kubectl top` muestra el consumo bajo carga y el stack de monitoreo corre en su propio namespace.

![kubectl: pods, servicio, PDB y consumo](docs/evidencias/17-kubectl-recursos.png)

### 14. Prometheus recolectando métricas

Prometheus descubre los dos pods mediante el ServiceMonitor y los lee cada 15 segundos. Las cuatro alertas de los SLO quedan cargadas como reglas.

![Targets de PagoÁgil en Prometheus](docs/evidencias/14-prometheus-targets.png)

![Reglas de alerta de PagoÁgil](docs/evidencias/15-prometheus-reglas.png)

### 15. Prueba de carga y dashboard de Grafana

Resultado de `k6 run k6/carga.js` con hasta 100 usuarios virtuales: 16 790 solicitudes, p95 de 5.27 ms y 0 % de fallas, dentro de todos los SLO.

![Resultado de k6](docs/evidencias/18-k6-resultados.png)

Dashboard de PagoÁgil durante el pico de carga: disponibilidad, latencia p50/p95/p99, errores 5xx, solicitudes por estado y por endpoint, CPU y memoria por pod frente a su límite, estado de los pods y réplicas. Los 4xx son las solicitudes inválidas que la prueba envía a propósito.

![Dashboard de PagoÁgil en Grafana durante k6](docs/evidencias/12-grafana-dashboard.png)

Dashboard de recursos de Kubernetes del namespace `pagoagil`: uso de CPU y memoria de cada pod frente a sus requests y limits.

![Recursos de los pods en Grafana](docs/evidencias/13-grafana-k8s-recursos.png)

### 16. Incidente simulado: alerta disparada y resuelta

Para validar el monitoreo de punta a punta se simuló una caída escalando el deployment a 0 réplicas.

| Hora (UTC) | Evento |
|---|---|
| 16:58:38 | Inicio: PagoÁgil queda sin pods |
| 16:59:27 | `PagoAgilCaido` pasa a *pending* |
| 17:00:27 | `PagoAgilCaido` pasa a *firing* y llega a Alertmanager con severidad `critical` |
| 17:01:22 | Remediación: se ejecuta de nuevo el pipeline de Jenkins (#2) |
| 17:01:52 | Servicio restaurado con 2 pods |
| 17:02:07 | La alerta se resuelve |

Tiempo de detección: 1 min 49 s. Tiempo de recuperación desde la alerta: 1 min 25 s.

![Alerta disparada en Prometheus](docs/evidencias/19-alerta-firing-prometheus.png)

![Alerta en Alertmanager](docs/evidencias/20-alerta-firing-alertmanager.png)

![Alerta disparada en Grafana](docs/evidencias/21-alerta-firing-grafana.png)

![Alerta resuelta en Prometheus](docs/evidencias/23-alerta-resuelta-prometheus.png)

![Alerta resuelta en Grafana](docs/evidencias/24-alerta-resuelta-grafana.png)

El dashboard muestra el pico de la prueba de carga y, después, la caída de réplicas a 0 y su recuperación.

![Dashboard durante el incidente](docs/evidencias/22-grafana-incidente.png)

### 17. Imagen firmada en GitHub Container Registry

El CI publica la imagen en GHCR con el commit como etiqueta. Las versiones `sha256-…` son la firma y el SBOM que cosign adjunta a cada imagen; son las que Jenkins verifica antes de desplegar.

![Paquete en GHCR](docs/evidencias/26-ghcr-paquete.png)

![Versiones de la imagen con su firma y SBOM](docs/evidencias/27-ghcr-versiones-firmadas.png)

### 18. Autorreparación en Kubernetes

Se borra uno de los dos pods y Kubernetes crea otro de inmediato para mantener las 2 réplicas, mientras el pod restante sigue atendiendo.

![Kubernetes reemplaza el pod borrado](docs/evidencias/28-k8s-autorreparacion.png)

### 19. Rollback automático en Jenkins

En una prueba del pipeline, antes de conectarlo a GitHub, la imagen se había construido solo para amd64 y el cluster de kind corre en arm64. Los pods nuevos no arrancaron, el rollout superó los 120 segundos y Jenkins volvió solo a la versión anterior. El servicio no se cayó, porque `maxUnavailable: 0` mantuvo los pods viejos atendiendo. A raíz de esto el CI construye la imagen para amd64 y arm64.

```text
+ kubectl -n pagoagil rollout status deployment/pagoagil --timeout=120s
Waiting for deployment "pagoagil" rollout to finish: 1 out of 2 new replicas have been updated...
error: timed out waiting for the condition
Stage "Prueba de humo" skipped due to earlier failure(s)
El despliegue falló, se vuelve a la versión anterior
+ kubectl -n pagoagil rollout undo deployment/pagoagil
deployment.apps/pagoagil rolled back
deployment "pagoagil" successfully rolled out
Finished: FAILURE
```

Log completo: [29-jenkins-rollback.txt](docs/evidencias/29-jenkins-rollback.txt)

### 20. Resultados de Snyk

El CI registra las dependencias de Python en Snyk con `snyk monitor` en cada push a `main`: 16 dependencias y 0 vulnerabilidades.

![Dependencias de Python en Snyk](docs/evidencias/30-snyk-dependencias.png)

El proyecto del `Dockerfile`, importado desde GitHub, analiza la imagen base `python:3.12-slim`: 93 vulnerabilidades, 0 críticas, 2 altas, 2 medias y 89 bajas, de las cuales 15 tienen corrección. Snyk sugiere `python:3.16-rc-alpine3.24`, con 13 bajas, pero es una versión candidata; el [informe de seguridad](docs/informe-seguridad.md) explica qué recomendamos en su lugar.

![Recomendación de imagen base en Snyk](docs/evidencias/31-snyk-imagen-base.png)

![Vulnerabilidades de la imagen por severidad](docs/evidencias/32-snyk-imagen-severidades.png)

### 21. Pestaña Security de GitHub

CodeQL, Snyk, Bandit y SonarCloud publican sus resultados en Code scanning. En `main` hay 0 alertas abiertas.

![Code scanning sin alertas abiertas](docs/evidencias/33-github-code-scanning.png)

Las 2 alertas cerradas son las que SonarCloud encontró en el `Dockerfile`: se ejecutaban scripts de pip al instalar y las dependencias no tenían versión fija. Las corregimos y quedaron cerradas como resueltas.

![Alertas de SonarCloud cerradas como resueltas](docs/evidencias/34-github-code-scanning-cerradas.png)
