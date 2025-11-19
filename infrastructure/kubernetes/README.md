# Kubernetes Deployment for RAG Factory Template

This directory contains Kubernetes manifests for deploying the RAG Factory Template to a Kubernetes cluster.

## Prerequisites

- Kubernetes cluster (1.24+)
- kubectl configured to access your cluster
- Storage class for persistent volumes
- Secrets configured for sensitive data

## Quick Start

1. **Create namespace:**
   ```bash
   kubectl apply -f namespace.yaml
   ```

2. **Configure secrets:**
   ```bash
   # Copy and edit the secret template
   cp secrets.example.yaml secrets.yaml
   # Edit secrets.yaml with your actual values
   kubectl apply -f secrets.yaml
   ```

3. **Configure ConfigMap:**
   ```bash
   # Copy and edit the configmap template
   cp configmap.example.yaml configmap.yaml
   # Edit configmap.yaml with your configuration
   kubectl apply -f configmap.yaml
   ```

4. **Deploy PostgreSQL:**
   ```bash
   kubectl apply -f postgres-pvc.yaml
   kubectl apply -f postgres-deployment.yaml
   kubectl apply -f postgres-service.yaml
   ```

5. **Deploy Backend:**
   ```bash
   kubectl apply -f backend-deployment.yaml
   kubectl apply -f backend-service.yaml
   ```

6. **Deploy Celery Worker:**
   ```bash
   kubectl apply -f celery-deployment.yaml
   ```

7. **Optional: Deploy Ingress:**
   ```bash
   kubectl apply -f ingress.yaml
   ```

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                         Ingress                              │
│                    (rag-factory.example.com)                 │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                    Backend Service                           │
│                    (LoadBalancer/ClusterIP)                  │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                    Backend Deployment                        │
│                    (3 replicas)                              │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                  PostgreSQL Service                          │
│                  (ClusterIP)                                 │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                PostgreSQL StatefulSet                        │
│                (1 replica + PVC)                             │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                  Celery Worker Deployment                    │
│                  (2 replicas)                                │
└─────────────────────────────────────────────────────────────┘
```

## Configuration

### Secrets (secrets.yaml)

Store sensitive data:
- Database credentials
- API keys (Google, OpenAI, Anthropic)
- S3 credentials
- Platform tokens (Telegram, WhatsApp)

### ConfigMap (configmap.yaml)

Store non-sensitive configuration:
- Application settings
- Feature flags
- Resource limits
- Embedding models

### Persistent Volumes

- PostgreSQL data: 20Gi (configurable)
- PostgreSQL backups: 50Gi (configurable)

## Scaling

### Backend
```bash
kubectl scale deployment rag-factory-backend --replicas=5 -n rag-factory
```

### Celery Workers
```bash
kubectl scale deployment rag-factory-celery-worker --replicas=4 -n rag-factory
```

## Monitoring

Check pod status:
```bash
kubectl get pods -n rag-factory
```

View logs:
```bash
kubectl logs -f deployment/rag-factory-backend -n rag-factory
kubectl logs -f deployment/rag-factory-celery-worker -n rag-factory
```

Check health:
```bash
kubectl exec -it deployment/rag-factory-backend -n rag-factory -- curl http://localhost:8000/api/v1/health
```

## Updating

Rolling update:
```bash
kubectl set image deployment/rag-factory-backend backend=your-registry/rag-factory:v2.0.0 -n rag-factory
```

## Backup and Restore

### Backup PostgreSQL
```bash
kubectl exec -it postgres-0 -n rag-factory -- pg_dump -U raguser rag_factory > backup.sql
```

### Restore PostgreSQL
```bash
cat backup.sql | kubectl exec -i postgres-0 -n rag-factory -- psql -U raguser rag_factory
```

## Troubleshooting

### Pod not starting
```bash
kubectl describe pod <pod-name> -n rag-factory
kubectl logs <pod-name> -n rag-factory
```

### Database connection issues
```bash
kubectl exec -it deployment/rag-factory-backend -n rag-factory -- env | grep POSTGRES
```

### Storage issues
```bash
kubectl get pvc -n rag-factory
kubectl describe pvc postgres-data -n rag-factory
```

## Production Considerations

1. **High Availability**: Use multiple replicas for backend and workers
2. **Database**: Consider managed PostgreSQL (AWS RDS, GCP Cloud SQL, Azure Database)
3. **Storage**: Use cloud S3 instead of MinIO
4. **Monitoring**: Integrate with Prometheus/Grafana
5. **Logging**: Use centralized logging (ELK, Loki)
6. **Secrets**: Use external secret management (Vault, AWS Secrets Manager)
7. **Ingress**: Configure TLS/SSL certificates
8. **Resource Limits**: Adjust based on workload
9. **Autoscaling**: Configure HPA for backend and workers
10. **Backup**: Automated database backups

## Security

- Use network policies to restrict pod communication
- Enable RBAC for service accounts
- Use Pod Security Standards
- Scan images for vulnerabilities
- Rotate secrets regularly
- Use TLS for all external communication
