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

Ensure you have **Docker** and **Docker Compose** installed.

### 1. Set environment variables
Copy the template and fill in any required variables:
```bash
cp .env.example .env
```

### 2. Startup databases, monitoring, and services
```bash
cd infrastructure/docker
docker compose up -d --build
```
This will start:
- **PostgreSQL** on `5432` with all database schemas initialized automatically.
- **Redis** on `6379`.
- **Kafka** + **Zookeeper** + **Kafka UI** on `8080`.
- **OpenTelemetry Collector** + **Prometheus** + **Grafana**.
- All **FastAPI Microservices** and the **React Frontend**.

### 3. Open the application
- Open [http://localhost](http://localhost) (routed via Nginx reverse proxy).
- Access Kafka UI dashboard at [http://localhost:8080](http://localhost:8080) to inspect message stream channels.
- Access Grafana at [http://localhost:3001](http://localhost:3001) for metrics dashboards.

---

## 🔍 System Architecture Documentation

Detailed documentation on designs, API specifications, and database schema mappings is situated in the `docs` directory:

1. [High Level Design & Service Communication](file:///c:/Users/bhara/OneDrive/Desktop/KPK/LLD%20PRACTICE/shopwave/docs/HLD.md)
2. [Sequence Flows & Saga Transaction Management](file:///c:/Users/bhara/OneDrive/Desktop/KPK/LLD%20PRACTICE/shopwave/docs/SEQUENCE_FLOWS.md)
3. [Database Schemas & Indexing Plan](file:///c:/Users/bhara/OneDrive/Desktop/KPK/LLD%20PRACTICE/shopwave/docs/DATABASE_SCHEMA.md)
4. [API Spec & Endpoint Contracts](file:///c:/Users/bhara/OneDrive/Desktop/KPK/LLD%20PRACTICE/shopwave/docs/API_CONTRACTS.md)
5. [Kubernetes Deployments](file:///c:/Users/bhara/OneDrive/Desktop/KPK/LLD%20PRACTICE/shopwave/docs/DEPLOYMENT.md)
