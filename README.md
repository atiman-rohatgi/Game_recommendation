AI-powered Game Discovery Platform

- Engineered a game recommendation backend for 90k games using vector embeddings and caching for frequent queries, reducing redundant computation and maintaining sub-100ms query latency.
- Containerized the backend with Docker and deployed it on AWS, enabling consistent deployment across environments.
- Built a JWT-authenticated API layer with rate limiting, integrating a localized LLM-based RAG chatbot connected to a Next.js frontend.
