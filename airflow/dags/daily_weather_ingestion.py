
import os
import subprocess
from datetime import timedelta

import pendulum

from airflow.sdk import dag, get_current_context, task

from src.pipeline.ingest_weather import run_daily_ingestion


DBT_EXECUTABLE = "/home/airflow/dbt-venv/bin/dbt"
DBT_PROJECT_DIR = "/opt/airflow/project/kenya_weather_dbt"
DBT_PROFILES_DIR = "/opt/airflow/config/dbt"
DBT_LOG_DIR = "/tmp/dbt-logs"
DBT_TARGET_DIR = "/tmp/dbt-target"


@dag(
    dag_id="daily_kenya_weather_ingestion",
    description="Ingest, transform, and test daily Kenya weather data.",
    schedule="0 10 * * *",
    start_date=pendulum.datetime(2026, 11, 24, tz="Africa/Nairobi"),
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
    },
    tags=["weather", "ingestion", "transformation", "daily"],
)
def daily_kenya_weather_ingestion():

    @task
    def ingest_weather():
        context = get_current_context()

        date_reference = (
            context.get("data_interval_end")
            or context.get("logical_date")
            or pendulum.now("Africa/Nairobi")
        )

        run_date = date_reference.in_timezone("Africa/Nairobi").date()

        results = run_daily_ingestion(
            run_date=run_date,
            rolling_days=7,
        )

        print(f"Ingestion completed successfully: {results}")

    @task
    def transform_and_test_weather():
        os.makedirs(DBT_LOG_DIR, exist_ok=True)
        os.makedirs(DBT_TARGET_DIR, exist_ok=True)

        command = [
            DBT_EXECUTABLE,
            "--log-path", DBT_LOG_DIR,
            "build",
            "--project-dir", DBT_PROJECT_DIR,
            "--profiles-dir", DBT_PROFILES_DIR,
            "--target-path", DBT_TARGET_DIR,
        ]

        subprocess.run(command, check=True)

        print("dbt transformations and data-quality tests completed successfully.")

    ingestion = ingest_weather()
    transformation = transform_and_test_weather()

    ingestion >> transformation


daily_kenya_weather_ingestion()
