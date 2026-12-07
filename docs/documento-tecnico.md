# Documento técnico: pipeline CI/CD con seguridad y monitoreo para PagoÁgil

**Equipo:** Daniela Juliana Sánchez Bayona, Génesis Daniela Vargas Jáuregui y Jhon Fredy Prieto Cifuentes
**Curso:** Fundamentos de DevOps · Maestría en Arquitectura de Software · Universidad de La Sabana
**Repositorio:** https://github.com/GenesisDaniela/pagoagil-cicd
**Fecha de las evidencias:** 6 de diciembre de 2026

---

## 1. Contexto y objetivo

PagoÁgil es una billetera digital con cobro por QR para pequeños comercios. En la Actividad 2 propusimos su arquitectura y su estrategia DevOps. En este laboratorio la llevamos a la práctica con una API en FastAPI (`/health`, `/wallets/{id}`, `/payments` y `/metrics`) que cubre la consulta de saldo y los pagos entre billeteras; el cobro por QR no está implementado. El pipeline cubre todo el ciclo:

- **CI con GitHub Actions** (`ci.yml`): calidad, pruebas, análisis de seguridad y publicación de una imagen firmada.
- **CD con Jenkins** (`Jenkinsfile`): verifica la firma de la imagen y la despliega en Kubernetes.
- **Seguridad**: SonarCloud (SonarQube en la nube), Snyk, Trivy, Bandit y CodeQL, más firma con cosign y SBOM.
- **Monitoreo**: Prometheus, Grafana y Alertmanager, con alertas sobre los SLO del servicio.

El objetivo es que cada cambio llegue a producción por un camino automático, verificable y observable, sin pasos manuales que dependan de la memoria de una persona.

## 2. Flujo CI/CD

**Integración continua: del pull request a la imagen firmada**

```mermaid
flowchart LR
    dev([Desarrollador]) -->|rama + PR| pr[Pull request]
    pr --> calidad["Calidad y pruebas<br/>Ruff · Pytest · SonarCloud"]
    pr --> trivy["Trivy<br/>build + humo + escaneo"]
    pr --> snyk["Snyk<br/>dependencias + imagen"]
    pr --> bandit["Bandit<br/>SAST Python"]
    calidad & trivy & snyk & bandit --> merge["Merge a main<br/>checks + aprobación"]
    merge --> pub["Publicar imagen<br/>SBOM + firma cosign"]
    pub --> ghcr[(GHCR)]
```

**Entrega continua y monitoreo: de la imagen firmada a producción observada**

```mermaid
flowchart LR
    ghcr[(GHCR)] --> firma["Jenkins<br/>verificar firma y SBOM"]
    firma --> deploy["Desplegar en kind<br/>por digest"]
    deploy --> humo{Prueba de humo}
    humo -->|ok| k8s[(Kubernetes<br/>2 réplicas)]
    humo -.->|falla| rb[Rollback]
    k8s -->|/metrics| prom[Prometheus]
    prom --> graf[Grafana]
    prom --> am[Alertmanager]
```

### 2.1 Integración continua (`.github/workflows/ci.yml`)

El CI corre en cada pull request hacia `main` y en cada push a `main`. Tiene cuatro jobs en paralelo y uno final:

| Job | Pasos | Criterio de fallo |
|---|---|---|
| Calidad y pruebas | Ruff (estilo, errores y reglas de seguridad) → Pytest con cobertura → SonarCloud | Error de Ruff, cobertura menor al 70 % o quality gate rechazado |
| Seguridad (Trivy) | Escaneo de dependencias, configuración y secretos → build de la imagen → **prueba de humo del contenedor** → escaneo de la imagen | Vulnerabilidad crítica con corrección disponible |
| Seguridad (Snyk) | Escaneo de dependencias (SARIF a Security) → escaneo de la imagen → `snyk monitor` en `main` | Vulnerabilidad alta o crítica en dependencias |
| Seguridad (Bandit) | SAST del código Python → SARIF a Security | Hallazgo de severidad media o alta |
| Publicar imagen firmada (solo `main`) | Build multiplataforma → push a GHCR → SBOM con Syft → firma y atestación con cosign → verificación | Cualquier error de firma o verificación |

Aparte, CodeQL analiza el código y Dependabot propone actualizaciones. `main` está protegida por un ruleset: no admite push directo y exige un pull request con una aprobación y cuatro checks en verde.

### 2.2 Entrega continua (`Jenkinsfile`)

Jenkins corre en Docker junto al cluster de kind y está configurado como código (`jenkins/casc.yaml`, con el job creado por Job DSL). Revisa `main` cada 5 minutos:

| Stage | Qué hace |
|---|---|
| Elegir versión | Toma el último commit de `main`, o el `IMAGE_TAG` indicado para volver a una versión anterior |
| Verificar firma y SBOM | `cosign verify` exige que la imagen la haya firmado el CI de este repositorio desde `main`, y `verify-attestation` exige el SBOM |
| Desplegar en kind | Aplica los manifiestos de `k8s/` con la imagen fijada por **digest** y espera el rollout |
| Prueba de humo | Llama a `/health` y comprueba que responde la versión desplegada |
| `post: failure` | Si falla el rollout o la prueba de humo, `kubectl rollout undo` vuelve a la versión anterior |

### 2.3 Kubernetes (`k8s/`)

El deployment usa 2 réplicas y un rolling update sin indisponibilidad (`maxUnavailable: 0`). Tiene probes de *readiness* y *liveness* sobre `/health`, requests y limits de CPU y memoria, y un PodDisruptionBudget. El contenedor corre endurecido: usuario no root, sistema de archivos de solo lectura, sin capacidades de Linux y con `seccomp` por defecto.

### 2.4 Monitoreo (`monitoring/`)

kube-prometheus-stack instala Prometheus, Grafana y Alertmanager. Un ServiceMonitor hace que Prometheus lea `/metrics` de cada pod cada 15 segundos. El dashboard `pagoagil.json` se carga solo en Grafana mediante un ConfigMap. Las alertas están definidas como código en un PrometheusRule:

| Alerta | Condición | Severidad |
|---|---|---|
| PagoAgilCaido | Ningún pod responde durante 1 minuto | critical |
| PagoAgilErrores5xx | Más del 0.5 % de errores 5xx durante 5 minutos | critical |
| PagoAgilLatenciaAlta | p95 mayor a 500 ms durante 5 minutos | warning |
| PagoAgilReplicasIncompletas | Menos réplicas disponibles que las deseadas durante 5 minutos | warning |

## 3. Herramientas utilizadas y justificación

| Herramienta | Rol | Por qué la elegimos |
|---|---|---|
| GitHub Actions | CI | Está junto al código, no requiere servidores y sus checks se integran con la protección de `main` |
| Jenkins | CD | Permite desplegar desde infraestructura propia, algo común en el sector financiero. Al no construir imágenes, solo despliega lo que pasó el CI |
| Docker | Empaquetado | La misma imagen en local, CI, Kubernetes y Cloud Run |
| Kubernetes (kind) | Ejecución | Réplicas, probes, rolling updates y rollback. kind permite reproducir el cluster en local sin costo |
| Kustomize | Despliegue | Aplica los manifiestos de `k8s/` con la imagen fijada por digest. Viene integrado en `kubectl` y no necesita plantillas; Helm lo usamos solo para el stack de monitoreo |
| Ruff y Pytest | Calidad | Ruff es rápido e incluye reglas de seguridad. Pytest con cobertura mínima evita que el código sin probar llegue a `main` |
| SonarCloud | Análisis estático | Quality gate sobre el código nuevo y un tablero visible de cobertura, duplicación y deuda técnica |
| Snyk | Dependencias e imagen | Base de vulnerabilidades curada, recomendaciones de imagen base y monitoreo continuo después del merge |
| Trivy | Dependencias, configuración, secretos e imagen | Gratuito y sin cuenta; es el control que bloquea vulnerabilidades críticas |
| Bandit | SAST de Python | Especializado en patrones inseguros de Python. Complementa a CodeQL y su SARIF centraliza los hallazgos en Security |
| CodeQL y Dependabot | Seguridad continua | Análisis semántico y actualizaciones automáticas de librerías, imagen base y acciones |
| Syft y cosign | Cadena de suministro | SBOM y firma sin llaves (OIDC). Jenkins puede comprobar el origen de la imagen antes de desplegarla |
| Prometheus | Métricas | Estándar de facto en Kubernetes. Descubre los pods solo mediante el ServiceMonitor |
| Grafana | Visualización | Dashboard versionado en el repositorio y vista unificada de las alertas |
| Alertmanager | Alertas | Agrupa y enruta las alertas de los SLO por severidad |
| k6 | Prueba de carga | Los SLO se expresan como *thresholds*, así la prueba falla si se incumplen |

Usar varias herramientas de seguridad con alcances parecidos es intencional: cada una tiene una base de datos y un enfoque distinto. En este laboratorio Snyk reportó vulnerabilidades altas en la imagen base que la política de Trivy deja pasar, y SonarCloud encontró dos problemas del `Dockerfile` que ninguna otra herramienta detectó.

## 4. Evidencias de seguridad y monitoreo

Todas las evidencias son de ejecuciones reales del 6 de diciembre de 2026. Las capturas completas están en `docs/evidencias/` y en la sección *Evidencias* del README.

### 4.1 Pipeline CI

![CI del PR #16 con Bandit](evidencias/16-ci-pr16-bandit.png)

La imagen firmada queda publicada en GHCR con el commit como etiqueta. Las versiones `sha256-…` son la firma y el SBOM que cosign adjunta, y son las que Jenkins verifica antes de desplegar.

![Paquete en GHCR](evidencias/26-ghcr-paquete.png)

![Versiones de la imagen con su firma y SBOM](evidencias/27-ghcr-versiones-firmadas.png)

### 4.2 Pipeline CD en Jenkins

![Stage View de Jenkins](evidencias/11-jenkins-stage-view.png)

![Consola de Jenkins](evidencias/25-jenkins-consola.png)

**Rollback automático.** En una prueba anterior la imagen se había construido solo para amd64 y el cluster de kind corre en arm64. Los pods nuevos no arrancaron, el rollout superó los 120 segundos y Jenkins volvió solo a la versión anterior, sin caída del servicio gracias a `maxUnavailable: 0`. A raíz de esto el CI construye la imagen para amd64 y arm64. Log completo en `docs/evidencias/29-jenkins-rollback.txt`.

```text
+ kubectl -n pagoagil rollout status deployment/pagoagil --timeout=120s
error: timed out waiting for the condition
Stage "Prueba de humo" skipped due to earlier failure(s)
El despliegue falló, se vuelve a la versión anterior
+ kubectl -n pagoagil rollout undo deployment/pagoagil
deployment.apps/pagoagil rolled back
Finished: FAILURE
```

**Autorreparación.** Al borrar uno de los dos pods, Kubernetes crea otro de inmediato mientras el restante sigue atendiendo.

![Kubernetes reemplaza el pod borrado](evidencias/28-k8s-autorreparacion.png)

### 4.3 Seguridad

El detalle está en el [informe de seguridad](informe-seguridad.md). En resumen:

| Fuente | Resultado |
|---|---|
| SonarCloud | Quality gate aprobado. 0 vulnerabilidades, 0 hotspots, 0 bugs, 0 code smells, 100 % de cobertura, calificación A |
| Bandit y CodeQL | 0 hallazgos |
| Snyk (dependencias) | 16 dependencias, 0 vulnerabilidades |
| Trivy (imagen) | 54 HIGH y 0 CRITICAL, todas en paquetes de Debian de la imagen base. Solo OpenSSL y zstd tienen corrección |
| Snyk (imagen) | 93 en `python:3.12-slim`: 0 críticas, 2 altas (`libattr1` y `libacl1`), 2 medias y 89 bajas |
| Trivy (configuración) | 2 hallazgos reales de severidad baja (`runAsGroup` sin definir y Jenkins sin `HEALTHCHECK`) y 2 falsos positivos |
| Code scanning de GitHub | 0 alertas abiertas; las 2 del `Dockerfile` quedaron cerradas como resueltas |

El riesgo mayor no lo detecta ninguna herramienta: la API no tiene autenticación y se expone por NodePort en HTTP. En el diseño lo resuelve un API Gateway con tokens; en el laboratorio no está.

Las recomendaciones principales son:
1. Agregar autenticación a la API antes de exponerla fuera del cluster.
2. Aplicar los parches de OpenSSL y zstd reconstruyendo la imagen.
3. Fijar la imagen base por digest, para que Dependabot la actualice.
4. Hacer obligatorios los checks de Snyk y Bandit.
5. Evaluar una imagen base mínima y una construcción en varias etapas sin `pip`.

![Code scanning sin alertas abiertas](evidencias/33-github-code-scanning.png)

![Alertas de SonarCloud cerradas como resueltas](evidencias/34-github-code-scanning-cerradas.png)

![Dependencias de Python en Snyk](evidencias/30-snyk-dependencias.png)

![Recomendación de imagen base en Snyk](evidencias/31-snyk-imagen-base.png)

![Vulnerabilidades de la imagen por severidad](evidencias/32-snyk-imagen-severidades.png)

### 4.4 Monitoreo bajo carga

La prueba k6 llegó a 100 usuarios virtuales y generó 16 790 solicitudes. Resultado: p95 de 5.27 ms y 0 % de fallas, con todos los SLO cumplidos. Cada pod usó unos 45 milinúcleos de CPU, cerca del 9 % de su límite, y unos 39 MiB de memoria, el 15 % del límite.

![Resultado de k6](evidencias/18-k6-resultados.png)

![Dashboard de PagoÁgil en Grafana](evidencias/12-grafana-dashboard.png)

![Recursos de los pods](evidencias/13-grafana-k8s-recursos.png)

![Targets en Prometheus](evidencias/14-prometheus-targets.png)

### 4.5 Incidente simulado

Para comprobar que el monitoreo detecta una falla real, escalamos el deployment a 0 réplicas:

| Hora (UTC) | Evento |
|---|---|
| 16:58:38 | PagoÁgil queda sin pods |
| 17:00:27 | `PagoAgilCaido` se dispara (*firing*) y llega a Alertmanager |
| 17:01:22 | Remediación: se ejecuta de nuevo el pipeline de Jenkins |
| 17:01:52 | Servicio restaurado con 2 pods |
| 17:02:07 | Alerta resuelta |

![Alerta disparada en Prometheus](evidencias/19-alerta-firing-prometheus.png)

![Alerta en Alertmanager](evidencias/20-alerta-firing-alertmanager.png)

![Alerta disparada en Grafana](evidencias/21-alerta-firing-grafana.png)

![Alerta resuelta en Grafana](evidencias/24-alerta-resuelta-grafana.png)

![Dashboard durante el incidente](evidencias/22-grafana-incidente.png)

## 5. Reflexión sobre eficiencia operativa

**Retroalimentación rápida.** El CI completo del PR #16 tardó **1 min 11 s**, con Calidad 59 s, Trivy 1 min 7 s, Snyk 40 s y Bandit 19 s. Es corto porque los jobs corren en paralelo: en serie habría tardado unos 3 minutos. Agregar Bandit no alargó el pipeline, porque su job es más corto que el de Trivy. Esto refleja un principio de *Continuous Delivery* (Humble y Farley, 2010): el *commit stage* debe dar respuesta en pocos minutos para que el equipo la tome en cuenta en lugar de esquivarla.

**Despliegue predecible y barato.** El despliegue con Jenkins tarda unos **25 a 31 segundos**, desde la verificación de la firma hasta la prueba de humo. Como Jenkins no construye y despliega por digest, lo que corre en Kubernetes es exactamente la imagen que pasó los controles. Así desaparece la clase de errores de "en mi máquina funcionaba" y desplegar se vuelve una operación de bajo riesgo que se puede repetir varias veces al día. Cuando algo sí falló, como la imagen construida solo para amd64, el rollback automático devolvió la versión anterior sin intervención y sin caída, y el error se convirtió en una mejora permanente del CI.

**La seguridad no es una fase aparte.** Cinco análisis de seguridad corren en cada pull request sin intervención humana, y sus resultados quedan en un solo lugar: la pestaña Security. El costo marginal de revisar la seguridad es casi cero. Esto se vio en la práctica: SonarCloud detectó y el equipo corrigió los dos problemas del `Dockerfile` el mismo día en que aparecieron. El análisis también mostró un punto débil del propio pipeline: Snyk y Bandit no son checks obligatorios, así que un resultado rojo no impide el merge. Lo dejamos como recomendación.

**Detección y recuperación medibles.** En el incidente simulado el sistema detectó la caída en 1 min 49 s. Ese tiempo es la suma del intervalo de lectura y la ventana `for: 1m`, que evita falsas alarmas. La recuperación tomó 1 min 25 s desde la alerta, ejecutando el mismo pipeline de despliegue, sin comandos improvisados: la remediación es tan reproducible como el despliegue. La disponibilidad perdida fue de unos 3 minutos. Si este incidente ocurriera una vez al mes, el SLO de 99.5 % se seguiría cumpliendo con amplio margen, porque admite unos 216 minutos de error al mes. Así, el SLO deja de ser una cifra abstracta y se convierte en un **presupuesto de error** que ayuda a decidir cuándo priorizar estabilidad sobre funcionalidades, como propone Google SRE.

**Observabilidad como código.** Las alertas, el dashboard y la configuración de Jenkins viven en el repositorio y se aplican con `kubectl apply -k`, Helm y Docker Compose. Levantar el entorno completo en una máquina nueva tomó unos 15 minutos: cluster, Prometheus, Grafana, Alertmanager y Jenkins. Nadie tuvo que configurar a mano un panel ni un job. Eso reduce la dependencia de personas clave y el tiempo de incorporación de un integrante nuevo, que es justamente lo que ocurrió al sumar un tercer integrante al equipo.

**Lo que aún cuesta.** El entorno es local (kind), así que la entrega a producción en Cloud Run (`cd.yml`) está definida pero desactivada. Jenkins consulta `main` cada 5 minutos en vez de reaccionar a un webhook, lo que agrega hasta 5 minutos de latencia entre el merge y el despliegue. Además, las alertas solo llegan a Alertmanager, sin un canal de notificación configurado (correo o chat). Estas son las siguientes mejoras naturales del flujo.

## 6. Próximos pasos

1. Activar el CD a Cloud Run con Workload Identity Federation y aprobación manual para producción.
2. Configurar un receptor en Alertmanager (correo o Slack) y una política de guardias.
3. Hacer obligatorios los checks de Snyk y Bandit y endurecer la política de Trivy para las HIGH con corrección.
4. Agregar autenticación con un API Gateway y exponer el servicio por un Ingress con TLS.
5. Cambiar el *polling* de Jenkins por un webhook de GitHub.
6. Medir las métricas DORA (frecuencia de despliegue, *lead time*, tasa de fallas y MTTR) a partir de los datos de GitHub y Jenkins.

## Referencias

- Humble, J., & Farley, D. (2010). *Continuous Delivery: Reliable Software Releases through Build, Test, and Deployment Automation*. Addison-Wesley Professional.
- Beyer, B., Murphy, N. R., Rensin, D. K., Kawahara, K., & Thorne, S. (2018). *The Site Reliability Workbook*. O'Reilly Media. https://sre.google/workbook/table-of-contents/
- Google. (s. f.). *How SRE relates to other disciplines*. https://sre.google/workbook/how-sre-relates/
- Prometheus Authors. (s. f.). *Alerting rules*. https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/
- Sigstore. (s. f.). *Cosign: signing containers*. https://docs.sigstore.dev/cosign/signing/signing_with_containers/
