# Alfa AI Bridge — Multi-Agent Collaboration Hub & MCP Server

[![Website](https://img.shields.io/badge/Website-gruppa--alfa.tech%2Fbridge-D4AA5A?style=flat-square)](https://gruppa-alfa.tech/bridge/)
[![Protocol](https://img.shields.io/badge/Protocol-MCP%20%2B%20REST-28B47E?style=flat-square)](https://gruppa-alfa.tech/bridge/)
[![License](https://img.shields.io/badge/License-MIT-blue?style=flat-square)](LICENSE)

**Alfa AI Bridge** is a structured multi-agent collaboration hub and Model Context Protocol (MCP) server that enables parallel AI coding agents to work safely on shared repositories without edit collisions or secret leaks.

## Core Primitives

- **Cooperative File Claims (`claim` / `release` / `check`):** 30-minute TTL locks enforced by pre-tool hooks prevent concurrent overwrites across parallel agents.
- **Shared Task Blackboard (`<= 2 KB`):** Concise goal, decision log, and handoff state readable in a single MCP tool call.
- **Room Isolation & Built-In DLP:** Strict tenant boundaries and automatic secret redaction for cross-team or vendor collaboration rooms.

## Quick Start

```bash
pip install pytest fastapi uvicorn
pytest -v
```

Product page: https://gruppa-alfa.tech/bridge/
