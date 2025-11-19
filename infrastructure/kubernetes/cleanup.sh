#!/bin/bash
# ============================================================================
# RAG Factory Template - Kubernetes Cleanup Script
# ============================================================================
# This script removes all RAG Factory resources from Kubernetes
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

cleanup_resources() {
    print_info "Removing RAG Factory resources..."
    
    # Delete HPA
    kubectl delete -f hpa.yaml --ignore-not-found=true
    
    # Delete Ingress
    kubectl delete -f ingress.yaml --ignore-not-found=true
    
    # Delete Celery Worker
    kubectl delete -f celery-deployment.yaml --ignore-not-found=true
    
    # Delete Backend
    kubectl delete -f backend-service.yaml --ignore-not-found=true
    kubectl delete -f backend-deployment.yaml --ignore-not-found=true
    
    # Delete PostgreSQL
    kubectl delete -f postgres-service.yaml --ignore-not-found=true
    kubectl delete -f postgres-deployment.yaml --ignore-not-found=true
    
    # Delete ConfigMap and Secrets
    kubectl delete -f configmap.yaml --ignore-not-found=true
    kubectl delete -f secrets.yaml --ignore-not-found=true
    
    print_info "Resources deleted successfully!"
}

cleanup_pvcs() {
    print_warning "Do you want to delete Persistent Volume Claims (this will delete all data)?"
    read -p "Delete PVCs? (y/N) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        kubectl delete -f postgres-pvc.yaml --ignore-not-found=true
        print_info "PVCs deleted!"
    else
        print_info "PVCs preserved."
    fi
}

cleanup_namespace() {
    print_warning "Do you want to delete the entire namespace?"
    read -p "Delete namespace? (y/N) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        kubectl delete namespace rag-factory --ignore-not-found=true
        print_info "Namespace deleted!"
    else
        print_info "Namespace preserved."
    fi
}

# Main cleanup flow
main() {
    echo "=============================================="
    echo "RAG Factory Template - Kubernetes Cleanup"
    echo "=============================================="
    echo ""
    
    print_warning "This will remove RAG Factory from your Kubernetes cluster."
    read -p "Continue? (y/N) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        print_info "Cleanup cancelled."
        exit 0
    fi
    
    cleanup_resources
    cleanup_pvcs
    cleanup_namespace
    
    echo ""
    print_info "✅ Cleanup completed!"
}

# Run main function
main
