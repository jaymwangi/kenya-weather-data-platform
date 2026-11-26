
FROM apache/airflow:3.4.0-python3.12

USER airflow

COPY airflow/requirements.txt /requirements.txt
COPY airflow/dbt-requirements.txt /dbt-requirements.txt

RUN pip install --no-cache-dir \
    "apache-airflow==${AIRFLOW_VERSION}" \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-3.12.txt" \
    -r /requirements.txt

RUN python -m venv /home/airflow/dbt-venv

RUN /home/airflow/dbt-venv/bin/pip install --no-cache-dir \
    -r /dbt-requirements.txt
