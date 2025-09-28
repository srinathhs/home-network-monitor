#!/bin/bash
# Deployment script for Network Monitoring System - Homelab Edition

set -e

# Configuration
COMPOSE_FILE="docker-compose.yml"
LOG_FILE="./logs/deployment.log"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging function
log() {
    echo -e "${BLUE}[$(date '+%Y-%m-%d %H:%M:%S')]${NC} $1" | tee -a "$LOG_FILE"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1" | tee -a "$LOG_FILE"
}

success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1" | tee -a "$LOG_FILE"
}

warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1" | tee -a "$LOG_FILE"
}

# Function to check prerequisites
check_prerequisites() {
    log "Checking prerequisites..."
    
    # Check if Docker is installed and running
    if ! command -v docker &> /dev/null; then
        error "Docker is not installed"
        exit 1
    fi
    
    if ! docker info &> /dev/null; then
        error "Docker daemon is not running"
        exit 1
    fi
    
    # Check if Docker Compose is available
    if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null; then
        error "Docker Compose is not installed"
        exit 1
    fi
    

    
    success "Prerequisites check passed"
}

# Function to create necessary directories
create_directories() {
    log "Creating necessary directories..."
    
    mkdir -p "./logs/postgres"
    mkdir -p "./logs/monitoring-service"
    
    success "Directories created"
}





# Function to deploy services
deploy() {
    log "Starting deployment..."
    
    # Pull latest images
    log "Pulling latest images..."
    docker-compose -f $COMPOSE_FILE pull
    
    # Build monitoring service
    log "Building monitoring service..."
    docker-compose -f $COMPOSE_FILE build monitoring-service
    
    # Start all services (Docker Compose handles the dependencies)
    log "Starting all services..."
    docker-compose -f $COMPOSE_FILE up -d
    
    success "Deployment completed - Docker Compose is handling service dependencies"
    log "Use './deploy.sh logs' to monitor startup progress"
}



# Function to show usage
usage() {
    echo "Usage: $0 [COMMAND] [OPTIONS]"
    echo ""
    echo "Commands:"
    echo "  deploy                          Deploy the monitoring system"
    echo "  status                          Show service status"
    echo "  logs [service]                  Show logs for service"
    echo "  stop                            Stop all services"
    echo "  restart [service]               Restart service(s)"
    echo ""
    echo "Examples:"
    echo "  $0 deploy                       Deploy the system"
    echo "  $0 status                       Show service status"
    echo "  $0 logs monitoring-service      Show monitoring service logs"
}

# Main script logic
case "${1:-}" in
    "deploy")
        check_prerequisites
        create_directories
        deploy
        ;;
    "status")
        log "Checking service status..."
        docker-compose ps
        ;;
    "logs")
        if [ -n "${2:-}" ]; then
            docker-compose logs -f "$2"
        else
            docker-compose logs -f
        fi
        ;;
    "stop")
        log "Stopping all services..."
        docker-compose down
        success "All services stopped"
        ;;
    "restart")
        if [ -n "${2:-}" ]; then
            log "Restarting service: $2"
            docker-compose restart "$2"
        else
            log "Restarting all services..."
            docker-compose restart
        fi
        success "Restart completed"
        ;;
    *)
        usage
        exit 1
        ;;
esac