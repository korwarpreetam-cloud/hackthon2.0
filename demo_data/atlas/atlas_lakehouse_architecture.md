# Project Atlas — Lakehouse Architecture Specification
**Document ID**: DOC-ATL-002  
**Author**: Priya Patel (Senior Data Engineer & Tech Lead)  
**Date**: 2026-08-10  
**Classification**: INTERNAL  
**Project**: PRJ-ATL  

## 1. Architectural Strategy
Project Atlas standardizes organizational analytics around modern modular ELT architecture:
- **Extraction & Loading**: Airbyte connectors streaming change data capture (CDC).
- **Transformation Engine**: dbt Cloud orchestrating modular SQL models.
- **Analytics Store**: Snowflake Enterprise Warehouse.
- **File Storage Format**: Parquet with columnar compression.

## 2. SLA & Performance Targets
- Batch ingestion jobs must finish before 06:00 IST daily.
- Query p95 response time for dashboard queries must remain under 3.5 seconds.
