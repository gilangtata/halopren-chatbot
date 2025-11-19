#!/bin/bash
# ============================================================================
# RAG Factory Template - Kubernetes Deployment Script
# ============================================================================
# This script automates the deployment of RAG Factory to Kubernetes
# ============================================================================

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Functions
print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

check_prerequisites() {
    print_info "Checking prerequisites..."
    
    if ! command -v kubectl &> /dev/null; then
        print_error "kubectl not found. Please install kubectl."
        exit 1
    fi
    
    if ! kubectl cluster-info &> /dev/null; then
        print_error "Cannot connect to Kubernetes cluster. Please configure kubectl."
        exit 1
    fi
    
    print_info "Prerequisites check passed!"
}

create_namespace() {
    print_info "Creating namespace..."
    kubectl apply -f namespace.yaml
}

create_secrets() {
    print_info "Creating secrets..."
    
    if [ ! -f "secrets.yaml" ]; then
        print_error "secrets.yaml not found!"
        print_warning "Please copy secrets.example.yaml to secrets.yaml and fill in your values."
        exit 1
    fi
    
    kubectl apply -f secrets.yaml
    print_info "Secrets created successfully!"
}

create_configmap() {
    print_info "Creating ConfigMap..."
    
    if [ ! -f "configmap.yaml" ]; then
        print_warning "configmap.yaml not found. Using example..."
        cp configmap.example.yaml configmap.yaml
    fi
    
    kubectl apply -f configmap.yaml
    print_info "ConfigMap created successfully!"
}

deploy_postgres() {
    print_info "Deploying PostgreSQL..."
    
    kubectl apply -f postgres-pvc.yaml
    kubectl apply -f postgres-deployment.yaml
    kubectl apply -f postgres-service.yaml
    
    print_info "Waiting for PostgreSQL to be ready..."
    kubectl wait --for=condition=ready pod -l app=postgres -n rag-factory --timeout=300s
    
    print_info "PostgreSQL deployed successfully!"
}

deploy_backend() {
    print_info "Deploying Backend..."
    
    kubectl apply -f backend-deployment.yaml
    kubectl apply -f backend-service.yaml
    
    print_info "Waiting for Backend to be ready..."
    kubectl wait --for=condition=available deployment/rag-factory-backend -n rag-factory --timeout=300s
    
    print_info "Backend deployed successfully!"
}

deploy_celery() {
    print_info "Deploying Celery Worker..."
    
    kubectl apply -f celery-deployment.yaml
    
    print_info "Waiting for Celery Worker to be ready..."
    kubectl wait --for=condition=available deployment/rag-factory-celery-worker -n rag-factory --timeout=300s
    
    print_info "Celery Worker deployed successfully!"
}

deploy_ingress() {
    print_info "Deploying Ingress..."
    
    if [ -f "ingress.yaml" ]; then
        kubectl apply -f ingress.yaml
        print_info "Ingress deployed successfully!"
    else
        print_warning "ingress.yaml not found. Skipping ingress deployment."
    fi
}

deploy_hpa() {
    print_info "Deploying Horizontal Pod Autoscaler..."
    
    if [ -f "hpa.yaml" ]; then
        kubectl apply -f hpa.yaml
        print_info "HPA deployed successfully!"
    else
        print_warning "hpa.yaml not found. Skipping HPA deployment."
    fi
}

show_status() {
    print_info "Deployment Status:"
    echo ""
    kubectl get all -n rag-factory
    echo ""
    print_info "Service URLs:"
    kubectl get svc -n rag-factory
}

# Main deployment flow
main() {
    echo "=============================================="
    echo "RAG Factory Template - Kubernetes Deployment"
    echo "=============================================="
    echo ""
    
    check_prerequisites
    
    print_warning "This will deploy RAG Factory to your Kubernetes cluster."
    read -p "Continue? (y/N) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        print_info "Deployment cancelled."
        exit 0
    fi
    
    create_namespace
    create_secrets
    create_configmap
    deploy_postgres
    deploy_backend
    deploy_celery
    deploy_ingress
    deploy_hpa
    
    echo ""
    print_info "✅ Deployment completed successfully!"
    echo ""
    show_status
    echo ""
    print_info "To access the API:"
    print_info "  kubectl port-forward svc/rag-factory-backend-service 8000:80 -n rag-factory"
    print_info "  Then visit: http://localhost:8000/docs"
}

# Run main function
main
