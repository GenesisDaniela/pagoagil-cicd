pipeline {
  agent any

  environment {
    REGISTRY = 'docker.io/TU_USUARIO'
    IMAGE    = "${REGISTRY}/pagoagil-api"
    TAG      = "${env.GIT_COMMIT ? env.GIT_COMMIT.take(7) : env.BUILD_NUMBER}"
  }

  options {
    timestamps()
    timeout(time: 15, unit: 'MINUTES')
    disableConcurrentBuilds()
  }

  stages {
    stage('Clonar repositorio') {
      steps {
        checkout scm
      }
    }

    stage('Pruebas') {
      agent {
        docker {
          image 'python:3.12-slim'
          reuseNode true
        }
      }
      steps {
        sh '''
          python -m venv .venv
          . .venv/bin/activate
          pip install -r requirements-dev.txt
          ruff check .
          pytest
        '''
      }
    }

    stage('Construir imagen Docker') {
      steps {
        sh "docker build -t ${IMAGE}:${TAG} ."
      }
    }

    stage('Escanear imagen con Trivy') {
      steps {
        sh "trivy image --severity HIGH,CRITICAL --format table --output trivy-imagen.txt ${IMAGE}:${TAG}"
        sh "trivy image --severity CRITICAL --ignore-unfixed --exit-code 1 ${IMAGE}:${TAG}"
      }
      post {
        always {
          archiveArtifacts artifacts: 'trivy-imagen.txt', allowEmptyArchive: true
        }
      }
    }

    stage('Publicar en el registro') {
      steps {
        withCredentials([usernamePassword(credentialsId: 'registry-creds',
                                          usernameVariable: 'REG_USER',
                                          passwordVariable: 'REG_PASS')]) {
          sh 'echo "$REG_PASS" | docker login "${REGISTRY%%/*}" -u "$REG_USER" --password-stdin'
          sh "docker push ${IMAGE}:${TAG}"
        }
      }
    }
  }

  post {
    always {
      sh 'docker logout || true'
    }
  }
}
