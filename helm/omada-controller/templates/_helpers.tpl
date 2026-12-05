{{/*
Chart name, truncated/sanitized for use in resource names.
*/}}
{{- define "omada-controller.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/*
Fully qualified app name. Truncated at 63 chars (Kubernetes name length limit),
trimming any trailing "-" left by truncation.
*/}}
{{- define "omada-controller.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- $name := default .Chart.Name .Values.nameOverride -}}
{{- if contains $name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{- define "omada-controller.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "omada-controller.labels" -}}
helm.sh/chart: {{ include "omada-controller.chart" . }}
{{ include "omada-controller.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{- define "omada-controller.selectorLabels" -}}
app.kubernetes.io/name: {{ include "omada-controller.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "omada-controller.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{- default (include "omada-controller.fullname" .) .Values.serviceAccount.name -}}
{{- else -}}
{{- default "default" .Values.serviceAccount.name -}}
{{- end -}}
{{- end -}}

{{/*
Ingress backend port: a Service port name or number, else the default name.
*/}}
{{- define "omada-controller.ingressPort" -}}
{{- $port := index . 0 | default (index . 1) -}}
{{- if kindIs "string" $port -}}
name: {{ $port }}
{{- else -}}
number: {{ int $port }}
{{- end -}}
{{- end -}}
