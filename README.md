# ShopWave — Production-Grade Distributed E-Commerce Platform

ShopWave is an enterprise-grade, cloud-native microservices application. This project demonstrates highly scalable distributed system architectures using FastAPI, React, TypeScript, Kafka event streaming, Redis caching & rate limiting, PostgreSQL logical database isolation, OpenTelemetry distributed tracing, and Kubernetes orchestrations.

---

## 🛠️ Tech Stack & Service Ports

| Service | Technology | Port | DB/Cache Schema |
| :--- | :--- | :--- | :--- |
| **Gateway Service** | FastAPI + Redis rate limit | `8000` | Redis rate limit bucket |
| **Auth Service** | FastAPI + JWT + RBAC | `8001` | `shopwave_auth` + Redis session blacklist |
| **User Service** | FastAPI + lazy profile load | `8002` | `shopwave_users` |
| **Product Service** | FastAPI + Redis CQRS Cache | `8003` | `shopwave_products` + Redis catalog |
| **Order Service** | FastAPI + Saga Orchestration | `8004` | `shopwave_orders` |
| **Payment Service** | FastAPI + Stripe Mock | `8005` | `shopwave_payments` |
| **Notification Service**| FastAPI + WebSocket server | `8006` | WebSocket Client Connections |
| **Frontend App** | React + React Query + Tailwind | `3000` | N/A |
| **NGINX Proxy** | Nginx Reverse Proxy | `80` / `443` | N/A |

---

## 🚀 Quickstart Local Run

Ensure you have **Docker** and **Docker Compose** installed and running on your machine.

### 1. Set environment variables
Copy the environment template from the root directory:
```bash
# In Linux / macOS / Git Bash
cp .env.example .env

# In PowerShell
Copy-Item .env.example .env
```

### 2. Launch the Platform
Navigate to the docker infrastructure directory and start all services:
```bash
cd infrastructure/docker
docker compose up -d --build
```

This command builds and orchestrates all 25 containerized components:
- **PostgreSQL** (`5432`): Multi-schema relational database initialized automatically.
- **Redis** (`6379`): Cache & API Gateway rate-limiting store.
- **Kafka + Zookeeper + Kafka UI** (`8080`): Distributed event bus and stream dashboard.
- **Observability Stack**: OpenTelemetry Collector (`4317/4318`), Prometheus (`9090`), and Grafana (`3001`).
- **Backend Microservices**: Gateway (`8000`), Auth (`8001`), User (`8002`), Product (`8003`), Order (`8004`), Payment (`8005`), Notification (`8006`).
- **React Frontend & NGINX Reverse Proxy** (`80`): Single Entry-point proxying traffic to services.

### 3. Verify Container Status
Check that all containers are healthy and running:
```bash
docker compose ps
```

### 4. Access Application Dashboards
- **React Frontend UI**: [http://localhost](http://localhost)
- **API Gateway Docs (Swagger)**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Kafka UI Stream Dashboard**: [http://localhost:8080](http://localhost:8080)
- **Grafana Observability Metrics**: [http://localhost:3001](http://localhost:3001) *(Login: `admin` / `grafana_secret_2024`)*

### 5. Stop the Platform
To tear down the containers and preserve persistent database volumes:
```bash
docker compose down
```

---

## 🔍 System Architecture Documentation

Detailed documentation on designs, API specifications, and database schema mappings is situated in the `docs` directory:

1. [High Level Design & Service Communication](docs/HLD.md)
2. [Sequence Flows & Saga Transaction Management](docs/SEQUENCE_FLOWS.md)
3. [Database Schemas & Indexing Plan](docs/DATABASE_SCHEMA.md)
4. [API Spec & Endpoint Contracts](docs/API_CONTRACTS.md)
5. [Kubernetes Deployments](docs/DEPLOYMENT.md)
