# Fraud Loss ETL

A personal data engineering project using Python, Apache Airflow,
PostgreSQL, Docker Compose, and pytest.

The planned data source is the public synthetic PaySim transaction
dataset. Future work will introduce synthetic late-arriving fraud loss
events.

## Current scope

The local development environment is implemented and verified.

- Airflow can discover and execute a manually triggered DAG.
- The verification task connects to PostgreSQL and runs SELECT 1.
- A pytest check validates DAG imports and basic configuration.

Transaction ingestion, transformations, and fraud loss processing
are not implemented yet.

## Technology versions

- Apache Airflow: 3.1.3
- Python: 3.12, provided by the Airflow image
- PostgreSQL: 16.6
- pytest: 8.4.2

Image tags and direct dependencies are pinned. Airflow runtime
dependencies use the official constraints for Airflow 3.1.3 and Python 3.12.
Images are not pinned by digest, and development dependencies are not
fully locked transitively.

## Repository structure

```text
.
├── dags/
│   └── environment_smoke_test.py
├── src/
│   └── fraud_loss_etl/
│       └── __init__.py
├── tests/
│   └── test_dag_imports.py
├── data/
│   └── README.md
├── docker/
│   └── airflow/
│       └── Dockerfile
├── compose.yaml
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── .gitignore
└── README.md
```

## Services

| Service | Purpose |
|---|---|
| airflow-db | Stores Airflow metadata, including DAG and task run states. |
| warehouse-db | Stores future business data in a separate PostgreSQL instance. |
| airflow-init | Migrates the Airflow metadata schema, then exits. |
| airflow-api-server | Serves the UI and APIs, including the task execution API. |
| airflow-scheduler | Schedules tasks and runs task processes using LocalExecutor. |
| airflow-dag-processor | Discovers and parses DAG files. |

LocalExecutor avoids the need for Redis and Celery workers in this
single-machine environment.

The metadata database and warehouse use separate services and volumes
to make their responsibilities explicit. This costs more resources
than using a single PostgreSQL instance.

No triggerer is configured because the verification DAG does not use
deferrable operators.

## Storage and configuration

- `dags/`, `src/`, and `tests/` are read-only bind mounts.
  Local file changes become available inside the containers without
  rebuilding the image.
- Named volumes persist PostgreSQL data and Airflow task logs.
- `.env` contains local configuration and must not be committed.
- `.env.example` contains placeholders for creating a local `.env`.
- `AIRFLOW_UID` sets the Airflow container user ID.
- `AIRFLOW_PORT` sets the local UI port.
- `AIRFLOW_JWT_SECRET` is shared by Airflow components for internal
  authentication.
- `AIRFLOW_CONN_WAREHOUSE` defines the warehouse connection.
- New DAGs start paused and the verification DAG has no automatic schedule.
- Task parallelism is limited to 2.
- Database health checks gate initialization and dependent services.
- PostgreSQL services are not published to host ports.
- The UI binds to localhost only.

This is a local learning configuration. It uses development database
passwords and Simple Auth Manager with all-admin access enabled.
It is not suitable for public deployment.

## Prerequisites

- Docker Desktop with Docker Compose v2
- Git

A local Airflow, PostgreSQL, or Python installation is not required.
VS Code is the recommended editor.

The environment can be resource-intensive on an 8 GB Mac.
Stop unused containers and monitor macOS Memory Pressure.

## First startup

Run commands from the repository root.

1. Copy the configuration template:

   ```bash
   cp .env.example .env
   ```

2. Generate a local secret:

   ```bash
   openssl rand -hex 32
   ```

   Paste the result into `AIRFLOW_JWT_SECRET` in `.env`.
   On macOS, keep `AIRFLOW_UID=50000`.

3. Validate and start the environment:

   ```bash
   docker compose config --quiet
   docker compose up -d --build
   ```

4. Check service status:

   ```bash
   docker compose ps -a
   ```

   `airflow-init` should exit with code 0.
   The other services should remain running.

5. Open http://localhost:8080, or the port configured in `.env`.

## Run the verification DAG

1. Wait for `environment_smoke_test` to appear in the UI.
2. Unpause the DAG.
3. Trigger a manual run.
4. Open the `check_warehouse` task logs.

Expected log message:

```text
Warehouse connection verified: SELECT 1 returned 1.
```

The task only executes SELECT 1. It does not create business tables
or process transactions.

Discovery of newly added DAG files can take several minutes,
depending on the DAG bundle refresh interval.

## Run checks

Validate Compose configuration:

```bash
docker compose config --quiet
```

Check installed dependency compatibility:

```bash
docker compose exec airflow-scheduler python -m pip check
```

Run DAG tests:

```bash
docker compose exec airflow-scheduler python -m pytest /opt/airflow/tests -v
```

The pytest check validates DAG parsing and basic configuration.
It does not execute the task or verify database connectivity.
Use the manual DAG run for that verification.

## Ingestion verification

Verified locally using the first 10,000 PaySim records:

- First load: 10,000 rows committed.
- Total loader elapsed time: 0.77 seconds.
- Repeated load: skipped; no additional rows inserted.
- Database count: 10,000 rows, with source record numbers 1–10,000.
- File metadata row count matched the transaction count.

Sample SHA-256:
94c7051bc509df090e40fc43c47a3c4011f6b8ad15aad28a6bcd58d091f039a3

The sample contains the first 10,000 records and is used for ingestion
verification. It is not a representative random sample.
The timing is a single local observation, not a benchmark.

## Stop and restart

Stop services while keeping containers and data:

```bash
docker compose stop
```

Restart existing containers:

```bash
docker compose start
```

After changing Compose configuration or `.env`, apply changes with:

```bash
docker compose up -d
```

After changing dependencies or the Dockerfile:

```bash
docker compose up -d --build
```

Remove containers and the Compose network while retaining named volumes:

```bash
docker compose down
```

Start again after `down`:

```bash
docker compose up -d
```

### Destructive reset

The following command also deletes database and log volumes:

```bash
docker compose down -v
```

Use it only when intentionally resetting all local runtime data.

## Troubleshooting

### DAG not visible

Confirm the file is saved and visible inside the DAG processor:

```bash
docker compose exec airflow-dag-processor ls -l /opt/airflow/dags
```

Check parsing errors and processor logs:

```bash
docker compose exec airflow-scheduler airflow dags list-import-errors
docker compose logs --tail=100 airflow-dag-processor
```

Allow time for file discovery, refresh the UI, and clear UI filters.

### Task fails

Open the task logs in the UI first. For service-level issues:

```bash
docker compose logs --tail=100 airflow-scheduler airflow-api-server
docker compose logs --tail=100 warehouse-db
```

### No tests collected

Ensure `tests/test_dag_imports.py` exists and is saved.
Test functions must start with `test_`.

```bash
docker compose exec airflow-scheduler ls -la /opt/airflow/tests
```

### Port 8080 is occupied

Set `AIRFLOW_PORT=8081` in `.env`, then run:

```bash
docker compose up -d
```

Open http://localhost:8081.

### Mac becomes slow

Inspect container usage:

```bash
docker stats --no-stream
```

Check Memory Pressure in macOS Activity Monitor. Stop other workloads
or stop this environment when not in use:

```bash
docker compose stop
```

## Verification record

Verified during initial setup on the developer's Mac:

- Airflow image build and version checks.
- Python dependency compatibility check.
- PostgreSQL and Airflow service startup.
- DAG discovery and parsing.
- Successful manual DAG execution against the warehouse.
- Passing pytest DAG import/configuration check.

Not yet verified:

- Automated CI.
- Setup on a second machine.
- Transaction ingestion or fraud loss processing.

## Dataset policy

Do not commit PaySim transaction files to Git.
Follow the license and usage terms of the selected dataset source.
The repository's code license does not grant rights to external datasets.