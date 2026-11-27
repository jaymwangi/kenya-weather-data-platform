SELECT
    location_id,
    weather_date,
    avg_temperature_2m,
    min_temperature_2m,
    max_temperature_2m,
    total_precipitation,
    avg_relative_humidity_2m,
    avg_wind_speed_10m,
    observation_count

FROM {{ ref('int_weather_daily') }}