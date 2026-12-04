FROM ghcr.io/sigstore/cosign/cosign:v3.1.5 AS cosign
FROM registry.k8s.io/kubectl:v1.33.9 AS kubectl

FROM jenkins/jenkins:2.580.3-lts-jdk21

USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends jq \
 && rm -rf /var/lib/apt/lists/*
COPY --from=cosign /ko-app/cosign /usr/local/bin/cosign
COPY --from=kubectl /bin/kubectl /usr/local/bin/kubectl
USER jenkins

ENV JAVA_OPTS=-Djenkins.install.runSetupWizard=false \
    CASC_JENKINS_CONFIG=/usr/share/jenkins/ref/casc.yaml

COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
COPY casc.yaml /usr/share/jenkins/ref/casc.yaml
