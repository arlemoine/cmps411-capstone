# Infrastructure Overview

This document explains each component in our healthcare AI system and how they connect during normal operation.

## Development Environment

### Docker Compose

Orchestrates all containers on your local machine for development and testing.

### Chat UI (React + TypeScript)

The web interface where users interact with the system. Runs on port 3000 locally.

### LLM Orchestrator (Python/FastAPI)

Routes user queries to either AWS Bedrock (for AI/RAG queries) or MCP Server (for database queries). Runs on port 8080 locally.

### MCP Server (Python/FastAPI)

Provides safe, scoped access to patient data through predefined tools. Runs on port 8000 locally.

### PostgreSQL Container

Local database for development. Runs on port 5432.

## Production Environment (AWS)

### Internet Users

End users accessing the application through their web browsers.

### Route 53

AWS DNS service that translates your domain name (healthcare-ai.your-domain.com) into the ALB's IP address.

### VPC (Virtual Private Cloud)

Your private network in AWS. Contains three subnets for security and organization.

#### Public Subnet

Subnet with internet access for components that need to be publicly reachable.

##### Application Load Balancer (ALB)

Receives HTTPS traffic from the internet and forwards it to the Chat UI containers. Handles SSL certificates and distributes traffic across multiple containers.

##### NAT Gateway

Provides internet access for containers in the private subnet. Allows them to make outbound calls to AWS services (Bedrock, Secrets Manager, CloudWatch) while remaining hidden from the internet.

#### Private Subnet

Isolated subnet where your application containers run. No direct internet access.

##### ECS Service - Chat UI

The React frontend running as a container on ECS Fargate. Receives traffic from the ALB and communicates with the Orchestrator.

##### ECS Service - LLM Orchestrator

The Python backend that routes queries. Calls AWS Bedrock for AI processing and MCP Server for database queries.

##### ECS Service - MCP Server

The database access layer. Executes predefined queries against PostgreSQL and returns structured data.

#### Data Subnet

Isolated subnet for database resources.

##### RDS PostgreSQL

Managed PostgreSQL database with encryption and automatic backups. Only accessible from the private subnet.

### AWS Managed Services (Outside VPC)

These services run in AWS's infrastructure, not your VPC. Your containers access them via the NAT Gateway.

#### AWS Bedrock

AI service providing Claude LLM and embeddings for RAG (Retrieval-Augmented Generation) queries.

#### AWS Secrets Manager

Stores sensitive credentials like database passwords and JWT secrets. Containers fetch these at startup.

#### CloudWatch

Collects logs and metrics from all containers for monitoring and debugging.

#### ECR (Elastic Container Registry)

Stores Docker images. ECS pulls images from here when deploying or scaling containers.

## How They Connect

### User Request Flow

1. User types a query in their browser
2. Request goes to Route 53 for DNS resolution
3. Route 53 returns the ALB's IP address
4. User's browser connects to the ALB
5. ALB forwards the request to Chat UI container
6. Chat UI sends the query to Orchestrator
7. Orchestrator determines if it needs AI (Bedrock) or database (MCP Server)
8. If AI: Orchestrator calls Bedrock through NAT Gateway
9. If database: Orchestrator calls MCP Server, which queries PostgreSQL
10. Response flows back through the chain to the user

### Container to AWS Services Flow

When containers need to call AWS services:

1. Container in private subnet makes a request
2. Request is routed to NAT Gateway in public subnet
3. NAT Gateway sends the request to the AWS service
4. Response comes back through NAT Gateway to the container

### Deployment Flow

When new code is pushed:

1. CI/CD pipeline runs tests
2. Docker images are built and pushed to ECR
3. Terraform updates AWS infrastructure
4. ECS pulls new images from ECR
5. New containers replace old ones with zero downtime

## Development vs Production

**Development**: Everything runs locally in Docker containers. Fast iteration, easy debugging, no AWS costs.

**Production**: Containers run on AWS ECS Fargate with managed services. Highly available, scalable, and secure for real users.
