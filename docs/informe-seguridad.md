# Informe de seguridad – PagoÁgil

**Fecha del análisis:** 6 de diciembre de 2026
**Commit analizado:** `9c60289` (PR #16), sobre la base de `main` en `677fa0a`
**Fuente:** ejecuciones reales del CI en GitHub Actions, la pestaña Security del repositorio y el proyecto en SonarCloud.

## 1. Cómo se integra la seguridad en el pipeline

Cada pull request pasa por cinco controles de seguridad automáticos. Ninguno se ejecuta a mano. El ruleset de `main` exige una aprobación y cuatro checks en verde: *Calidad y pruebas*, *Seguridad (Trivy)*, *SonarCloud Code Analysis* y *Analizar código* (CodeQL).

| Herramienta | Qué revisa | Dónde se ve el resultado | Efecto en el merge |
|---|---|---|---|
| SonarCloud (SonarQube en la nube) | Calidad y seguridad del código, cobertura, duplicación y Dockerfile | Panel de SonarCloud, comentario en el PR y pestaña Security | **Bloquea**: el check *SonarCloud Code Analysis* (quality gate) es obligatorio |
| Snyk | Dependencias de Python (`requirements.txt`) e imagen Docker | Pestaña Security (SARIF) y panel de Snyk | Su check falla ante una vulnerabilidad alta o crítica en dependencias, pero todavía no es obligatorio (ver recomendación 6) |
| Trivy | Dependencias, configuración, secretos e imagen Docker | Log del job "Seguridad (Trivy)" | **Bloquea**: el check es obligatorio y falla ante una vulnerabilidad crítica que tenga solución |
| Bandit | Patrones inseguros en el código Python | Pestaña Security (SARIF) | Su check falla ante un hallazgo de severidad media o alta, pero todavía no es obligatorio (ver recomendación 6) |
| CodeQL | Análisis semántico de seguridad del código | Pestaña Security | **Bloquea**: el check *Analizar código* es obligatorio |

A esto se suman la firma de la imagen con cosign y su SBOM generado con Syft: Jenkins no despliega una imagen que no esté firmada por el CI de este repositorio. Además, Dependabot propone actualizaciones de librerías, de la imagen base y de las acciones.

## 2. Resultados

### 2.1 Código fuente: SonarCloud, Bandit y CodeQL

| Indicador (SonarCloud) | Valor |
|---|---|
| Quality gate | **Aprobado** |
| Vulnerabilidades | 0 |
| Security hotspots | 0 |
| Bugs | 0 |
| Code smells | 0 |
| Cobertura de pruebas | 100 % |
| Duplicación | 0 % |
| Calificación de seguridad, confiabilidad y mantenibilidad | A, A, A |

- **Bandit:** 0 hallazgos en `app/`.
- **CodeQL:** 0 alertas abiertas.

**Hallazgos ya corregidos.** SonarCloud detectó dos problemas de severidad media en el `Dockerfile` el 29 de noviembre, y se corrigieron el mismo día:

| Regla | Problema | Corrección |
|---|---|---|
| `docker:S8541` | Se ejecutaban scripts del gestor de paquetes durante la instalación | Instalación con `pip install --no-cache-dir -r requirements.txt` |
| `docker:S8544` | Dependencias sin versión fijada | Todas las versiones de `requirements.txt` quedaron fijadas |

### 2.2 Dependencias de Python: Snyk y Trivy

Snyk analizó 16 dependencias y Trivy, los paquetes instalados en la imagen. Ninguno de los dos encontró vulnerabilidades en las librerías de la aplicación: FastAPI, Starlette, Uvicorn, Pydantic, `prometheus-client`, etc.

### 2.3 Imagen Docker: Trivy y Snyk

Aquí sí hay hallazgos. Todos vienen de la **imagen base `python:3.12-slim` (Debian 13.8)**, no del código ni de las librerías del proyecto.

**Trivy:** 54 vulnerabilidades HIGH y 0 CRITICAL, que corresponden a 14 CVE distintos en 21 paquetes del sistema operativo.

| Paquetes afectados | CVE | Severidad | ¿Hay corrección? |
|---|---|---|---|
| util-linux y sus librerías (`libblkid1`, `libmount1`, `libuuid1`, `mount`, `login`, `bsdutils`…) | CVE-2026-76642, CVE-2026-78408, CVE-2026-78409, CVE-2026-78410 | HIGH | No, Debian aún no publica la corrección |
| `openssl`, `libssl3t64` | CVE-2026-107494, CVE-2026-124709 | HIGH | **Sí**, en 3.5.10-1~deb13u1 |
| `libzstd1` | CVE-2026-124851 | HIGH | **Sí**, en 1.5.7+dfsg-1+deb13u1 |
| `libsqlite3-0` | CVE-2026-119373, CVE-2026-119374, CVE-2026-119379 | HIGH | No |
| `ncurses` (`libncursesw6`, `libtinfo6`, `ncurses-base`) | CVE-2025-69720 | HIGH | No |
| `libacl1`, `libsystemd0`, `libudev1`, `perl-base` | CVE-2026-54369 y otros | HIGH | No |

**Snyk:** 93 vulnerabilidades en la imagen base: 0 críticas, 2 altas, 2 medias y 89 bajas.
- Las dos altas son *Link Following* en `libattr1` (SNYK-DEBIAN13-ATTR-17678182) y en `libacl1` (SNYK-DEBIAN13-ACL-17677866).
- Ambas llegan por `coreutils`, `sed` y `adduser`.
- Snyk sugiere como imagen alternativa `python:3.16-rc-alpine3.24`, que tendría 13 vulnerabilidades bajas.

**Por qué el pipeline no se bloquea:** la política del CI es fallar solo ante vulnerabilidades **críticas con corrección disponible**. Hoy hay 0 críticas. Las HIGH quedan registradas en el log y en el panel de Snyk para hacerles seguimiento.

**pip dentro de la imagen:** Trivy también marca `pip` 25.0.1, con 5 vulnerabilidades medias y 1 baja, todas corregidas en `pip` 26.2.0. `pip` solo se usa al construir la imagen; la API no lo necesita para correr.

### 2.4 Configuración: Trivy

El análisis inicial de Trivy identificó tres configuraciones inseguras en `k8s/deployment.yaml`. Se corrigió el hallazgo KSV-0021 mediante la incorporación de `runAsGroup: 10001` en el `securityContext` del contenedor `api`. Posteriormente, se ejecutó nuevamente el análisis estático con Trivy 0.77.0 para verificar la corrección.

| Regla | Archivo | Severidad | Análisis |
|---|---|---|---|
| KSV-0013: imagen sin etiqueta explícita | `k8s/deployment.yaml` | Media | Falso positivo. Kustomize reemplaza el nombre `pagoagil` y Jenkins despliega por digest |
| KSV-0110: workload en el namespace `default` | `k8s/deployment.yaml` | Baja | Falso positivo. El namespace `pagoagil` lo pone `k8s/kustomization.yaml` |
| KSV-0021: ausencia de `runAsGroup` explícito | `k8s/deployment.yaml` | Baja | **Corregido.** Se agregó `runAsGroup: 10001` al `securityContext` del contenedor `api` |
| DS-0026: sin `HEALTHCHECK` | `jenkins/Dockerfile` | Baja | Real, aunque es el Jenkins local del laboratorio |

**Validación de la corrección KSV-0021:** se ejecutó Trivy 0.77.0 sobre los manifiestos de Kubernetes antes y después del cambio.

| Indicador | Antes | Después |
|---|---:|---:|
| Configuraciones detectadas en `deployment.yaml` | 3 | 2 |
| Pruebas exitosas de Trivy | 95 | 96 |
| Pruebas fallidas de Trivy | 3 | 2 |
| KSV-0021 | Detectado | No detectado |

Los resultados confirman que Trivy dejó de detectar el hallazgo KSV-0021 después de incorporar `runAsGroup: 10001`.

## 3. Análisis de riesgo

- **Exposición real baja.** La mayoría de los CVE afectan utilidades de montaje (`util-linux`) y librerías que la API no usa en tiempo de ejecución. El contenedor tampoco tiene privilegios que permitan explotarlas:
  - corre como usuario sin privilegios (UID 10001)
  - el sistema de archivos raíz es de solo lectura
  - no tiene capacidades de Linux (`drop: ALL`) y no permite escalar privilegios
  - usa el perfil `seccomp` por defecto y no monta el token de la cuenta de servicio
- **OpenSSL y zstd son los únicos con corrección.** Las fallas de OpenSSL son de denegación de servicio en QUIC, y la API no usa QUIC ni TLS. El riesgo es bajo, pero como el parche existe, es lo primero que conviene aplicar.
- **El riesgo mayor no lo detecta ninguna herramienta.** La API no tiene autenticación: cualquiera que llegue al servicio puede consultar saldos o hacer pagos desde cualquier billetera. Además, el servicio se expone por NodePort en HTTP, sin TLS. En el diseño esto lo resuelve un API Gateway con tokens; en el laboratorio no está.

## 4. Recomendaciones de mejora

| # | Recomendación | Prioridad | Esfuerzo |
|---|---|---|---|
| 1 | Reconstruir la imagen con `apt-get upgrade` en el `Dockerfile`, o actualizar el digest de `python:3.12-slim` cuando Debian publique el parche. Esto aplica las correcciones de OpenSSL (CVE-2026-107494) y zstd (CVE-2026-124851). | Alta | Bajo |
| 2 | Fijar la imagen base por digest (`python:3.12-slim@sha256:…`) y dejar que Dependabot la actualice. Así cada cambio de base pasa por un PR con el CI completo. | Alta | Bajo |
| 3 | Evaluar una base mínima: distroless (`gcr.io/distroless/python3`), Chainguard o Alpine estable. Snyk muestra que Alpine baja de 93 a 13 vulnerabilidades. **No** usar la versión `rc` que sugiere Snyk en producción. | Media | Medio |
| 4 | Endurecer la política de Trivy de forma gradual: bloquear también las HIGH con corrección disponible (`severity: HIGH,CRITICAL` con `ignore-unfixed: true`). | Media | Bajo |
| 5 | Construir en varias etapas (*multi-stage build*): instalar dependencias en una etapa y copiar solo el entorno virtual a la final, sin `pip`, para reducir paquetes del sistema. | Media | Medio |
| 6 | Agregar *Seguridad (Snyk)* y *Seguridad (Bandit)* a los checks obligatorios del ruleset de `main`. Hoy fallan en rojo, pero no impiden el merge. | Alta | Bajo |
| 7 | Activar las **alertas de Dependabot** del repositorio. Hoy solo están activas las actualizaciones automáticas, y la API responde *"Dependabot alerts are disabled"*. | Media | Bajo |
| 8 | Revisar periódicamente el panel de Snyk, donde `snyk monitor` registra cada push a `main`, para detectar CVE nuevos sin esperar un cambio de código. | Baja | Bajo |
| 9 | Cuando exista persistencia real (Cloud SQL), agregar DAST con OWASP ZAP contra el entorno de staging, porque hoy solo hay análisis estático. | Baja | Medio |
| 10 | Agregar autenticación a la API, por ejemplo un API Gateway con tokens, antes de exponerla fuera del cluster. | Alta | Alto |
| 11 | Agregar runAsGroup: 10001 al Deployment. **Implementada y validada mediante análisis estático con Trivy 0.77.0.** | Media | Bajo |
| 12 | Exponer el servicio por un Ingress con TLS en lugar de NodePort. | Baja | Medio |
