pipeline {
  agent any

  environment {
    IMAGE     = 'ghcr.io/genesisdaniela/pagoagil-cicd'
    SIGNER    = 'https://github.com/GenesisDaniela/pagoagil-cicd/.github/workflows/ci.yml@refs/heads/main'
    ISSUER    = 'https://token.actions.githubusercontent.com'
    NAMESPACE = 'pagoagil'
    APP_URL   = 'http://pagoagil-control-plane:30080'
  }

  options {
    timestamps()
    timeout(time: 15, unit: 'MINUTES')
    disableConcurrentBuilds()
    buildDiscarder(logRotator(numToKeepStr: '20'))
  }

  stages {
    stage('Elegir versión') {
      steps {
        script {
          env.TAG = params.IMAGE_TAG?.trim() ?: sh(script: 'git rev-parse --short=7 HEAD', returnStdout: true).trim()
          currentBuild.displayName = "#${env.BUILD_NUMBER} ${env.TAG}"
        }
      }
    }

    stage('Verificar firma y SBOM') {
      steps {
        sh '''
          for intento in $(seq 1 20); do
            if cosign verify "$IMAGE:$TAG" \
                 --certificate-identity "$SIGNER" \
                 --certificate-oidc-issuer "$ISSUER" > firma.json; then
              break
            fi
            [ "$intento" -eq 20 ] && exit 1
            echo "La imagen $TAG todavía no está firmada, reintento en 30 s"
            sleep 30
          done

          cosign verify-attestation "$IMAGE:$TAG" --type spdxjson \
            --certificate-identity "$SIGNER" \
            --certificate-oidc-issuer "$ISSUER" > /dev/null
        '''
        script {
          env.DIGEST = sh(script: 'jq -r \'.[0].critical.image["docker-manifest-digest"]\' firma.json', returnStdout: true).trim()
        }
        echo "Imagen verificada: ${env.IMAGE}@${env.DIGEST}"
      }
    }

    stage('Desplegar en kind') {
      steps {
        writeFile file: 'despliegue/kustomization.yaml', text: """\
          apiVersion: kustomize.config.k8s.io/v1beta1
          kind: Kustomization
          resources:
            - ../k8s
          images:
            - name: ${env.IMAGE}
              digest: ${env.DIGEST}
          patches:
            - target:
                kind: Deployment
                name: pagoagil
              patch: |-
                - op: add
                  path: /spec/template/spec/containers/0/env
                  value:
                    - name: K_REVISION
                      value: "${env.TAG}"
          """.stripIndent()
        sh 'kubectl apply -k despliegue'
        script { env.DESPLEGADO = 'true' }
        sh 'kubectl -n "$NAMESPACE" rollout status deployment/pagoagil --timeout=120s'
      }
    }

    stage('Prueba de humo') {
      steps {
        sh '''
          for intento in $(seq 1 5); do
            if curl -fsS "$APP_URL/health" | jq -e --arg v "$TAG" '.status == "ok" and .version == $v'; then
              exit 0
            fi
            sleep 3
          done
          exit 1
        '''
      }
    }
  }

  post {
    failure {
      script {
        if (env.DESPLEGADO == 'true') {
          echo 'El despliegue falló, se vuelve a la versión anterior'
          sh '''
            kubectl -n "$NAMESPACE" rollout undo deployment/pagoagil
            kubectl -n "$NAMESPACE" rollout status deployment/pagoagil --timeout=120s
          '''
        }
      }
    }
  }
}
