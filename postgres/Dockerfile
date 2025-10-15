FROM postgres:16

# For now, we'll skip pandas - CSV can be imported manually or through the agents
# This dockerfile just sets up PostgreSQL with the schema

# Copy initialization script
COPY init-schema.sql /docker-entrypoint-initdb.d/01-init-schema.sql

# Set environment defaults
ENV POSTGRES_DB=richbooks
ENV POSTGRES_USER=richbooks
ENV POSTGRES_PASSWORD=richbooks123

EXPOSE 5432

