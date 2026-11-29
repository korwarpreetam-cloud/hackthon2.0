# Project Phoenix — Technical Architecture Specification
**Document ID**: DOC-PHX-002  
**Author**: Tariq Vance (Senior Staff Tech Lead)  
**Date**: 2026-09-15  
**Classification**: INTERNAL  
**Project**: PRJ-PHX  

## 1. System Overview
Project Phoenix introduces a high-availability Customer Experience Gateway orchestrating account management, billing dashboards, and order tracking.

## 2. Infrastructure Standards
- **Runtime**: Node.js 20 LTS with TypeScript.
- **Gateway**: Fastify reverse proxy routing to gRPC backend microservices.
- **Session Layer**: Redis Cluster with replication across availability zones.
- **Data Persistence**: PostgreSQL 16 with Read Replicas.

## 3. Deployment Constraints
To prevent race conditions during large customer traffic bursts, the database connection pool must maintain max 150 active connections per worker instance.
