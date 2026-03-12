# 🚀 Production Deployment Guide

## Overview
This guide covers deploying the Global AI-Powered Data Quality Pipeline to production environments including cloud platforms, Kubernetes, and traditional servers.

---

## 📋 **Pre-Deployment Checklist**

### ✅ Essential Configuration
- [ ] Set production database connection (PostgreSQL recommended)
- [ ] Configure Redis for caching (optional but recommended)
- [ ] Set up SMTP server for email notifications
- [ ] Configure Slack webhooks (if using Slack notifications)
- [ ] Generate secure JWT secret key
- [ ] Set up SSL/TLS certificates
- [ ] Configure CORS allowed origins
- [ ] Set environment-specific variables

### ✅ Security Requirements
- [ ] Change default API keys
- [ ] Enable HTTPS only
- [ ] Set up firewall rules
- [ ] Configure rate limiting
- [ ] Enable SQL injection protection (ORM handles this)
- [ ] Set up monitoring and alerting
- [ ] Configure backup schedules
- [ ] Review audit logging settings

---

## 🔧 **Environment Variables**

Create a `.env` file in the project root:

```bash
# Database Configuration
DATABASE_URL=postgresql://user:password@localhost:5432/dataquality
# For SQLite (development only):
# DATABASE_URL=sqlite:///./data_quality.db

# Redis Configuration (optional)
REDIS_URL=redis://localhost:6379/0

# JWT Authentication
SECRET_KEY=your-super-secret-jwt-key-change-this-in-production
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30

# SMTP Email Configuration
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-app-password

# Slack Configuration
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/YOUR/WEBHOOK/URL

# Application Settings
ENVIRONMENT=production
DEBUG=false
LOG_LEVEL=INFO
WORKERS=4

# CORS Configuration
ALLOWED_ORIGINS=https://yourdomain.com,https://app.yourdomain.com

# File Upload Limits
MAX_UPLOAD_SIZE=104857600  # 100MB in bytes
ALLOWED_FILE_TYPES=csv,xlsx,json,parquet

# Monitoring
SENTRY_DSN=https://your-sentry-dsn  # Optional
```

---

## 🐳 **Docker Deployment**

### 1. Create Dockerfile

```dockerfile
# Dockerfile
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD python -c "import requests; requests.get('http://localhost:8000/monitoring/health')"

# Run application
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
```

### 2. Create docker-compose.yml

```yaml
version: '3.8'

services:
  app:
    build: .
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql://postgres:password@db:5432/dataquality
      - REDIS_URL=redis://redis:6379/0
    env_file:
      - .env
    depends_on:
      - db
      - redis
    volumes:
      - ./uploads:/app/uploads
      - ./logs:/app/logs
    restart: unless-stopped
    networks:
      - app-network

  db:
    image: postgres:15-alpine
    environment:
      - POSTGRES_USER=postgres
      - POSTGRES_PASSWORD=password
      - POSTGRES_DB=dataquality
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    restart: unless-stopped
    networks:
      - app-network

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    restart: unless-stopped
    networks:
      - app-network

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf
      - ./ssl:/etc/nginx/ssl
    depends_on:
      - app
    restart: unless-stopped
    networks:
      - app-network

volumes:
  postgres_data:
  redis_data:

networks:
  app-network:
    driver: bridge
```

### 3. Build and Run

```bash
# Build image
docker-compose build

# Run migrations
docker-compose run app alembic upgrade head

# Start services
docker-compose up -d

# View logs
docker-compose logs -f app

# Stop services
docker-compose down
```

---

## ☸️ **Kubernetes Deployment**

### 1. Create ConfigMap

```yaml
# k8s/configmap.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: dataquality-config
data:
  ENVIRONMENT: "production"
  LOG_LEVEL: "INFO"
  REDIS_URL: "redis://redis-service:6379/0"
```

### 2. Create Secret

```yaml
# k8s/secret.yaml
apiVersion: v1
kind: Secret
metadata:
  name: dataquality-secrets
type: Opaque
stringData:
  DATABASE_URL: "postgresql://user:password@postgres-service:5432/dataquality"
  SECRET_KEY: "your-super-secret-jwt-key"
  SMTP_PASSWORD: "your-smtp-password"
```

### 3. Create Deployment

```yaml
# k8s/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: dataquality-app
spec:
  replicas: 3
  selector:
    matchLabels:
      app: dataquality
  template:
    metadata:
      labels:
        app: dataquality
    spec:
      containers:
      - name: app
        image: your-registry/dataquality:latest
        ports:
        - containerPort: 8000
        envFrom:
        - configMapRef:
            name: dataquality-config
        - secretRef:
            name: dataquality-secrets
        resources:
          requests:
            memory: "512Mi"
            cpu: "500m"
          limits:
            memory: "1Gi"
            cpu: "1000m"
        livenessProbe:
          httpGet:
            path: /monitoring/live
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /monitoring/ready
            port: 8000
          initialDelaySeconds: 10
          periodSeconds: 5
```

### 4. Create Service

```yaml
# k8s/service.yaml
apiVersion: v1
kind: Service
metadata:
  name: dataquality-service
spec:
  selector:
    app: dataquality
  ports:
  - protocol: TCP
    port: 80
    targetPort: 8000
  type: LoadBalancer
```

### 5. Create Ingress

```yaml
# k8s/ingress.yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: dataquality-ingress
  annotations:
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
spec:
  tls:
  - hosts:
    - api.yourdomain.com
    secretName: dataquality-tls
  rules:
  - host: api.yourdomain.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: dataquality-service
            port:
              number: 80
```

### 6. Deploy to Kubernetes

```bash
# Create namespace
kubectl create namespace dataquality

# Apply configurations
kubectl apply -f k8s/configmap.yaml -n dataquality
kubectl apply -f k8s/secret.yaml -n dataquality
kubectl apply -f k8s/deployment.yaml -n dataquality
kubectl apply -f k8s/service.yaml -n dataquality
kubectl apply -f k8s/ingress.yaml -n dataquality

# Check status
kubectl get pods -n dataquality
kubectl get svc -n dataquality

# View logs
kubectl logs -f deployment/dataquality-app -n dataquality

# Scale deployment
kubectl scale deployment dataquality-app --replicas=5 -n dataquality
```

---

## 🌐 **Cloud Platform Deployments**

### AWS (EC2 + RDS + ElastiCache)

```bash
# 1. Create RDS PostgreSQL instance
aws rds create-db-instance \
  --db-instance-identifier dataquality-db \
  --db-instance-class db.t3.medium \
  --engine postgres \
  --master-username admin \
  --master-user-password YourPassword \
  --allocated-storage 100

# 2. Create ElastiCache Redis cluster
aws elasticache create-cache-cluster \
  --cache-cluster-id dataquality-redis \
  --cache-node-type cache.t3.micro \
  --engine redis \
  --num-cache-nodes 1

# 3. Launch EC2 instance
aws ec2 run-instances \
  --image-id ami-xxxxxxxxx \
  --instance-type t3.medium \
  --key-name your-key \
  --security-groups dataquality-sg \
  --user-data file://deploy.sh

# 4. Set up Application Load Balancer
aws elbv2 create-load-balancer \
  --name dataquality-alb \
  --subnets subnet-xxx subnet-yyy \
  --security-groups sg-xxx
```

### Google Cloud Platform (Cloud Run)

```bash
# 1. Build and push image
gcloud builds submit --tag gcr.io/PROJECT_ID/dataquality

# 2. Deploy to Cloud Run
gcloud run deploy dataquality \
  --image gcr.io/PROJECT_ID/dataquality \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars DATABASE_URL=postgresql://... \
  --memory 2Gi \
  --cpu 2
```

### Azure (Container Instances)

```bash
# 1. Create resource group
az group create --name dataquality-rg --location eastus

# 2. Create PostgreSQL database
az postgres server create \
  --resource-group dataquality-rg \
  --name dataquality-db \
  --sku-name B_Gen5_1

# 3. Deploy container
az container create \
  --resource-group dataquality-rg \
  --name dataquality-app \
  --image your-registry/dataquality:latest \
  --ports 8000 \
  --environment-variables DATABASE_URL=postgresql://...
```

---

## 🔒 **Nginx Reverse Proxy Configuration**

```nginx
# nginx.conf
upstream dataquality_backend {
    server app:8000;
}

server {
    listen 80;
    server_name api.yourdomain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name api.yourdomain.com;

    ssl_certificate /etc/nginx/ssl/cert.pem;
    ssl_certificate_key /etc/nginx/ssl/key.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;

    client_max_body_size 100M;

    location / {
        proxy_pass http://dataquality_backend;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # WebSocket support (future)
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }

    location /docs {
        # Protect Swagger UI in production
        auth_basic "Restricted";
        auth_basic_user_file /etc/nginx/.htpasswd;
        proxy_pass http://dataquality_backend/docs;
    }
}
```

---

## 📊 **Database Setup (PostgreSQL)**

```bash
# 1. Create database
psql -U postgres
CREATE DATABASE dataquality;
CREATE USER dataquality_user WITH PASSWORD 'secure_password';
GRANT ALL PRIVILEGES ON DATABASE dataquality TO dataquality_user;

# 2. Run migrations
export DATABASE_URL=postgresql://dataquality_user:secure_password@localhost:5432/dataquality
alembic upgrade head

# 3. Create backup script
#!/bin/bash
# backup.sh
pg_dump -U dataquality_user dataquality | gzip > backup_$(date +%Y%m%d_%H%M%S).sql.gz

# 4. Schedule daily backups
crontab -e
0 2 * * * /path/to/backup.sh
```

---

## 🎯 **Performance Optimization**

### 1. Enable Gunicorn with Multiple Workers

```bash
# Install Gunicorn
pip install gunicorn

# Run with 4 workers
gunicorn app.main:app \
  --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000 \
  --timeout 120 \
  --access-logfile logs/access.log \
  --error-logfile logs/error.log
```

### 2. Configure Database Connection Pooling

```python
# app/db/session.py
from sqlalchemy import create_engine

engine = create_engine(
    DATABASE_URL,
    pool_size=20,
    max_overflow=40,
    pool_pre_ping=True,
    pool_recycle=3600
)
```

### 3. Enable Redis Caching

```python
# app/config.py
import os

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CACHE_TTL = 300  # 5 minutes
```

---

## 📈 **Monitoring & Observability**

### 1. Prometheus Metrics

```python
# Install prometheus_fastapi_instrumentator
pip install prometheus-fastapi-instrumentator

# app/main.py
from prometheus_fastapi_instrumentator import Instrumentator

Instrumentator().instrument(app).expose(app)
```

### 2. Sentry Error Tracking

```python
# Install Sentry SDK
pip install sentry-sdk

# app/main.py
import sentry_sdk

sentry_sdk.init(
    dsn=os.getenv("SENTRY_DSN"),
    traces_sample_rate=0.1,
    environment=os.getenv("ENVIRONMENT", "production")
)
```

### 3. Application Performance Monitoring (APM)

```python
# New Relic
pip install newrelic
newrelic-admin run-program uvicorn app.main:app

# DataDog
pip install ddtrace
ddtrace-run uvicorn app.main:app
```

---

## 🔄 **CI/CD Pipeline (GitHub Actions)**

```yaml
# .github/workflows/deploy.yml
name: Deploy to Production

on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      
      - name: Install dependencies
        run: pip install -r requirements.txt
      
      - name: Run tests
        run: pytest
      
      - name: Build Docker image
        run: docker build -t ${{ secrets.DOCKER_REGISTRY }}/dataquality:latest .
      
      - name: Push to registry
        run: docker push ${{ secrets.DOCKER_REGISTRY }}/dataquality:latest
      
      - name: Deploy to Kubernetes
        run: |
          kubectl set image deployment/dataquality-app \
            app=${{ secrets.DOCKER_REGISTRY }}/dataquality:latest
```

---

## 🛡️ **Security Best Practices**

1. **Enable HTTPS Only**: Use SSL/TLS certificates (Let's Encrypt)
2. **Set Strong JWT Secret**: Use 32+ character random string
3. **Implement Rate Limiting**: Prevent API abuse
4. **Use Environment Variables**: Never hardcode secrets
5. **Enable SQL Injection Protection**: Use ORM queries only
6. **Validate File Uploads**: Check file types and sizes
7. **Set CORS Properly**: Restrict to known origins
8. **Enable Audit Logging**: Track all critical operations
9. **Regular Security Updates**: Keep dependencies updated
10. **Database Backups**: Automated daily backups

---

## 📞 **Support & Troubleshooting**

### Common Issues

**Issue**: Database connection fails
```bash
# Solution: Check connection string
echo $DATABASE_URL
psql $DATABASE_URL -c "SELECT 1"
```

**Issue**: Redis unavailable
```bash
# Solution: Use in-memory cache (automatic fallback)
# Or start Redis:
docker run -d -p 6379:6379 redis:7-alpine
```

**Issue**: High memory usage
```bash
# Solution: Reduce worker count or add more RAM
# Check current usage:
docker stats
```

---

## 🎉 **Production Launch Checklist**

- [ ] Environment variables configured
- [ ] Database migrations applied
- [ ] SSL certificates installed
- [ ] Monitoring/alerting set up
- [ ] Backup schedule configured
- [ ] Load testing completed
- [ ] Documentation updated
- [ ] Rollback plan prepared
- [ ] Team training completed
- [ ] Go-live communication sent

**Your Data Quality Pipeline is production-ready! 🚀**
