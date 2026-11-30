import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import text

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.load.postgres_loader import create_db_engine


# ---------------------------------------------------------------------------
# Page configuration and shared presentation
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Kenya Weather Intelligence",
    page_icon="🌦️",
    layout="wide",
    initial_sidebar_state="expanded",
)

TIMEZONE = "Africa/Nairobi"
CHART_HEIGHT = 430
CHART_TEMPLATE = "plotly_white"

st.title("Kenya Weather Intelligence")
st.caption(
    "Historical weather analytics | Five Kenyan locations | "
    "Daily and hourly observations"
)


def style_chart(fig, y_title=None, height=CHART_HEIGHT, legend_title="Location"):
    """Apply consistent layout, axes, hover and legend formatting."""
    fig.update_layout(
        template=CHART_TEMPLATE,
        height=height,
        margin=dict(l=24, r=24, t=72, b=90),
        hovermode="x unified",
        legend=dict(
            title_text=legend_title,
            orientation="h",
            yanchor="top",
            y=-0.24,
            xanchor="left",
            x=0,
            groupclick="togglegroup",
        ),
        font=dict(size=12),
    )
    fig.update_xaxes(
        showgrid=True,
        gridcolor="rgba(128,128,128,0.15)",
        zeroline=False,
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor="rgba(128,128,128,0.15)",
        zeroline=False,
    )
    if y_title:
        fig.update_yaxes(title_text=y_title)
    return fig


def render_daily_line(data, y_column, y_title, chart_title, height=CHART_HEIGHT):
    fig = px.line(
        data.sort_values("weather_date"),
        x="weather_date",
        y=y_column,
        color="location_name",
        labels={
            "weather_date": "Date",
            y_column: y_title,
            "location_name": "Location",
        },
        title=chart_title,
    )
    fig.update_layout(xaxis_title="Date", yaxis_title=y_title)
    return style_chart(fig, y_title=y_title, height=height)


def render_hourly_line(data, y_column, y_title, chart_title):
    fig = px.line(
        data.sort_values("weather_timestamp"),
        x="weather_timestamp",
        y=y_column,
        color="location_name",
        labels={
            "weather_timestamp": "Time (Africa/Nairobi)",
            y_column: y_title,
            "location_name": "Location",
        },
        title=chart_title,
    )
    fig.update_layout(xaxis_title="Time (Africa/Nairobi)", yaxis_title=y_title)
    return style_chart(fig, y_title=y_title, height=370)


# ---------------------------------------------------------------------------
# Database access
# ---------------------------------------------------------------------------

@st.cache_resource
def get_engine():
    """Create one reusable SQLAlchemy engine for the dashboard process."""
    return create_db_engine()


@st.cache_data(ttl=300, show_spinner="Loading weather observations...")
def load_data():
    """Load and cache the daily and hourly analytical marts for five minutes."""
    engine = get_engine()

    daily_query = text("""
        SELECT
            f.weather_date,
            l.location_name,
            f.avg_temperature_2m,
            f.min_temperature_2m,
            f.max_temperature_2m,
            f.total_precipitation,
            f.avg_relative_humidity_2m,
            f.avg_wind_speed_10m,
            f.observation_count
        FROM analytics.fact_weather_daily AS f
        JOIN analytics.dim_locations AS l
            USING (location_id)
        ORDER BY f.weather_date, l.location_name
    """)

    hourly_query = text("""
        SELECT
            f.weather_timestamp,
            l.location_name,
            f.temperature_2m,
            f.relative_humidity_2m,
            f.precipitation,
            f.wind_speed_10m,
            f.wind_direction_10m,
            f.cloud_cover
        FROM analytics.fact_weather_hourly AS f
        JOIN analytics.dim_locations AS l
            USING (location_id)
        ORDER BY f.weather_timestamp, l.location_name
    """)

    with engine.connect() as connection:
        daily = pd.read_sql(daily_query, connection)
        hourly = pd.read_sql(hourly_query, connection)

    daily["weather_date"] = pd.to_datetime(daily["weather_date"]).dt.date

    # PostgreSQL timestamptz values are converted explicitly to Kenya time.
    hourly["weather_timestamp"] = (
        pd.to_datetime(hourly["weather_timestamp"], utc=True)
        .dt.tz_convert(TIMEZONE)
    )
    hourly["weather_date"] = hourly["weather_timestamp"].dt.date

    return daily, hourly


try:
    daily, hourly = load_data()
except Exception as exc:
    st.error("Unable to load weather data from PostgreSQL.")
    st.exception(exc)
    st.stop()

if daily.empty:
    st.error("The daily weather mart contains no observations.")
    st.stop()


# ---------------------------------------------------------------------------
# Shared filters
# ---------------------------------------------------------------------------

st.sidebar.title("Explore the data")
st.sidebar.caption("Apply filters to all five analytical sections.")
st.sidebar.divider()

min_date = daily["weather_date"].min()
max_date = daily["weather_date"].max()

date_range = st.sidebar.date_input(
    "Observation date range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
)

if isinstance(date_range, (tuple, list)):
    if len(date_range) == 2:
        start_date, end_date = date_range
    elif len(date_range) == 1:
        start_date = end_date = date_range[0]
    else:
        start_date, end_date = min_date, max_date
else:
    start_date = end_date = date_range

if start_date > end_date:
    st.sidebar.warning("The start date is after the end date; the dates were swapped.")
    start_date, end_date = end_date, start_date

locations = sorted(daily["location_name"].dropna().unique().tolist())
selected_locations = st.sidebar.multiselect(
    "Locations",
    options=locations,
    default=locations,
)

if not selected_locations:
    st.warning("Select at least one location to display the dashboard.")
    st.stop()

filtered_daily = daily[
    daily["weather_date"].between(start_date, end_date)
    & daily["location_name"].isin(selected_locations)
].copy()

filtered_hourly = hourly[
    hourly["weather_date"].between(start_date, end_date)
    & hourly["location_name"].isin(selected_locations)
].copy()

if filtered_daily.empty:
    st.warning("No daily observations are available for these filters.")
    st.stop()

latest_date = filtered_daily["weather_date"].max()
latest_daily = filtered_daily[filtered_daily["weather_date"] == latest_date]

st.caption(
    f"**Selected period:** {start_date:%d %b %Y} – {end_date:%d %b %Y}  |  "
    f"**Locations:** {len(selected_locations)}  |  "
    f"**Latest daily observations:** {latest_date:%d %b %Y}"
)


# ---------------------------------------------------------------------------
# Dashboard tabs
# ---------------------------------------------------------------------------

overview_tab, temperature_tab, rainfall_tab, conditions_tab, hourly_tab = st.tabs(
    [
        "Overview",
        "Temperature",
        "Rainfall",
        "Weather Conditions",
        "Hourly Analysis",
    ]
)


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------

with overview_tab:
    st.subheader("Weather Overview")
    st.caption(
        "The indicators below describe the latest available day in the selected "
        "period. Values are aggregated across the selected locations."
    )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric(
        "Mean temperature",
        f"{latest_daily['avg_temperature_2m'].mean():.1f} °C",
    )
    col2.metric(
        "Highest daily maximum",
        f"{latest_daily['max_temperature_2m'].max():.1f} °C",
    )
    col3.metric(
        "Mean daily precipitation",
        f"{latest_daily['total_precipitation'].mean():.1f} mm",
    )
    col4.metric(
        "Mean relative humidity",
        f"{latest_daily['avg_relative_humidity_2m'].mean():.1f}%",
    )

    st.caption(
        f"All four indicators use observations dated {latest_date:%d %B %Y}. "
        "Precipitation is the mean daily total across selected locations."
    )

    st.subheader("Daily Mean Temperature")
    fig = render_daily_line(
        filtered_daily,
        "avg_temperature_2m",
        "Mean temperature (°C)",
        "Daily mean temperature by location",
    )
    st.plotly_chart(
        fig, use_container_width=True, key="overview_daily_mean_temperature"
    )

    st.subheader("Location Summary")
    summary = (
        filtered_daily.groupby("location_name")
        .agg(
            mean_temperature_c=("avg_temperature_2m", "mean"),
            lowest_daily_minimum_c=("min_temperature_2m", "min"),
            highest_daily_maximum_c=("max_temperature_2m", "max"),
            mean_daily_precipitation_mm=("total_precipitation", "mean"),
            mean_relative_humidity_pct=("avg_relative_humidity_2m", "mean"),
            mean_wind_speed_kmh=("avg_wind_speed_10m", "mean"),
            days_observed=("weather_date", "nunique"),
        )
        .reset_index()
        .round(2)
        .rename(
            columns={
                "location_name": "Location",
                "mean_temperature_c": "Mean temperature (°C)",
                "lowest_daily_minimum_c": "Lowest daily minimum (°C)",
                "highest_daily_maximum_c": "Highest daily maximum (°C)",
                "mean_daily_precipitation_mm": "Mean daily precipitation (mm)",
                "mean_relative_humidity_pct": "Mean relative humidity (%)",
                "mean_wind_speed_kmh": "Mean wind speed (km/h)",
                "days_observed": "Days observed",
            }
        )
    )
    st.dataframe(
        summary,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Days observed": st.column_config.NumberColumn(format="%d"),
            "Mean temperature (°C)": st.column_config.NumberColumn(format="%.2f"),
            "Lowest daily minimum (°C)": st.column_config.NumberColumn(format="%.2f"),
            "Highest daily maximum (°C)": st.column_config.NumberColumn(format="%.2f"),
            "Mean daily precipitation (mm)": st.column_config.NumberColumn(format="%.2f"),
            "Mean relative humidity (%)": st.column_config.NumberColumn(format="%.2f"),
            "Mean wind speed (km/h)": st.column_config.NumberColumn(format="%.2f"),
        },
    )


# ---------------------------------------------------------------------------
# Temperature
# ---------------------------------------------------------------------------

with temperature_tab:
    st.subheader("Temperature Analysis")
    st.caption(
        "Explore daily mean temperatures and compare the daily minimum and "
        "maximum temperature ranges across locations."
    )

    fig = render_daily_line(
        filtered_daily,
        "avg_temperature_2m",
        "Mean temperature (°C)",
        "Daily mean temperature by location",
    )
    st.plotly_chart(
        fig, use_container_width=True, key="temperature_daily_mean"
    )

    st.subheader("Daily Minimum and Maximum Temperatures")
    temperature_range = filtered_daily.melt(
        id_vars=["weather_date", "location_name"],
        value_vars=["min_temperature_2m", "max_temperature_2m"],
        var_name="measurement",
        value_name="temperature",
    )
    temperature_range["measurement"] = temperature_range["measurement"].map(
        {
            "min_temperature_2m": "Daily minimum",
            "max_temperature_2m": "Daily maximum",
        }
    )

    fig = px.line(
        temperature_range.sort_values("weather_date"),
        x="weather_date",
        y="temperature",
        color="location_name",
        facet_row="measurement",
        labels={
            "weather_date": "Date",
            "temperature": "Temperature (°C)",
            "location_name": "Location",
            "measurement": "Measurement",
        },
        title="Daily minimum and maximum temperature by location",
    )
    fig.update_layout(
        template=CHART_TEMPLATE,
        height=690,
        margin=dict(l=24, r=24, t=85, b=95),
        hovermode="x unified",
        legend=dict(
            title_text="Location",
            orientation="h",
            yanchor="top",
            y=-0.18,
            xanchor="left",
            x=0,
        ),
    )
    fig.update_yaxes(matches=None, title_text="Temperature (°C)")
    fig.update_xaxes(showgrid=True, gridcolor="rgba(128,128,128,0.15)")
    st.plotly_chart(
        fig, use_container_width=True, key="temperature_minimum_maximum"
    )


# ---------------------------------------------------------------------------
# Rainfall
# ---------------------------------------------------------------------------

with rainfall_tab:
    st.subheader("Rainfall Analysis")
    st.caption(
        "Daily precipitation is measured in millimetres. Use the scale control "
        "to inspect ordinary rainfall alongside occasional high-precipitation days."
    )

    scale_col, note_col = st.columns([1, 2])
    with scale_col:
        use_log_scale = st.checkbox(
            "Use logarithmic precipitation scale",
            value=False,
            help=(
                "A logarithmic scale helps compare positive values across a wide "
                "range. Zero-precipitation observations are not displayed on this scale."
            ),
        )
    with note_col:
        st.caption(
            "The linear scale preserves direct differences in millimetres. "
            "The logarithmic scale is an alternative view, not a replacement."
        )

    rainfall_chart_data = filtered_daily.copy()
    if use_log_scale:
        rainfall_chart_data = rainfall_chart_data[
            rainfall_chart_data["total_precipitation"] > 0
        ]

    fig = px.line(
        rainfall_chart_data.sort_values("weather_date"),
        x="weather_date",
        y="total_precipitation",
        color="location_name",
        labels={
            "weather_date": "Date",
            "total_precipitation": "Daily precipitation (mm)",
            "location_name": "Location",
        },
        title="Daily precipitation by location",
    )
    fig.update_layout(xaxis_title="Date", yaxis_title="Daily precipitation (mm)")
    fig = style_chart(fig, y_title="Daily precipitation (mm)")
    if use_log_scale:
        fig.update_yaxes(type="log")
    st.plotly_chart(
        fig, use_container_width=True, key="rainfall_daily_precipitation"
    )

    st.subheader("Precipitation Summary by Location")
    rainfall_summary = (
        filtered_daily.groupby("location_name")
        .agg(
            mean_all_days_mm=("total_precipitation", "mean"),
            rainy_day_mean_mm=(
                "total_precipitation",
                lambda values: values[values > 0].mean(),
            ),
            rainy_days=("total_precipitation", lambda values: int((values > 0).sum())),
            dry_days=("total_precipitation", lambda values: int((values == 0).sum())),
            maximum_daily_mm=("total_precipitation", "max"),
        )
        .reset_index()
        .sort_values("mean_all_days_mm", ascending=False)
        .rename(
            columns={
                "location_name": "Location",
                "mean_all_days_mm": "Mean across all days (mm)",
                "rainy_day_mean_mm": "Mean on rainy days (mm)",
                "rainy_days": "Rainy days",
                "dry_days": "Days with zero precipitation",
                "maximum_daily_mm": "Maximum daily precipitation (mm)",
            }
        )
    )
    numeric_columns = [
        "Mean across all days (mm)",
        "Mean on rainy days (mm)",
        "Maximum daily precipitation (mm)",
    ]
    rainfall_summary[numeric_columns] = rainfall_summary[numeric_columns].round(2)

    st.dataframe(
        rainfall_summary,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Rainy days": st.column_config.NumberColumn(format="%d"),
            "Days with zero precipitation": st.column_config.NumberColumn(format="%d"),
        },
    )
    st.caption(
        "A rainy day is defined as a day with precipitation greater than 0 mm. "
        "The all-days mean includes dry days; the rainy-days mean excludes them."
    )

    st.subheader("Mean Daily Precipitation Comparison")
    comparison_data = rainfall_summary.melt(
        id_vars=["Location"],
        value_vars=[
            "Mean across all days (mm)",
            "Mean on rainy days (mm)",
        ],
        var_name="Average type",
        value_name="Mean precipitation (mm)",
    )
    fig = px.bar(
        comparison_data,
        x="Location",
        y="Mean precipitation (mm)",
        color="Average type",
        barmode="group",
        labels={
            "Location": "Location",
            "Mean precipitation (mm)": "Mean precipitation (mm)",
            "Average type": "Average calculation",
        },
        title="All-days average compared with rainy-days average",
    )
    fig.update_layout(
        template=CHART_TEMPLATE,
        height=430,
        margin=dict(l=24, r=24, t=72, b=35),
        yaxis_title="Mean precipitation (mm)",
        xaxis_title="Location",
        legend_title_text="Average calculation",
    )
    st.plotly_chart(
        fig, use_container_width=True, key="rainfall_average_comparison"
    )


# ---------------------------------------------------------------------------
# Weather conditions
# ---------------------------------------------------------------------------

with conditions_tab:
    st.subheader("Weather Conditions")
    st.caption(
        "Relative humidity and wind speed are presented separately because "
        "they use different units and measurement scales. Use the chart legends "
        "to isolate individual locations."
    )

    st.subheader("Relative Humidity")
    fig = render_daily_line(
        filtered_daily,
        "avg_relative_humidity_2m",
        "Mean relative humidity (%)",
        "Daily mean relative humidity by location",
    )
    st.plotly_chart(
        fig, use_container_width=True, key="conditions_daily_humidity"
    )

    st.subheader("Wind Speed")
    fig = render_daily_line(
        filtered_daily,
        "avg_wind_speed_10m",
        "Mean wind speed (km/h)",
        "Daily mean wind speed by location",
    )
    st.plotly_chart(
        fig, use_container_width=True, key="conditions_daily_wind_speed"
    )


# ---------------------------------------------------------------------------
# Hourly analysis
# ---------------------------------------------------------------------------

with hourly_tab:
    st.subheader("Hourly Weather Analysis")
    st.caption(
        "Select a day to compare hourly conditions across the selected locations. "
        "All timestamps are displayed in Africa/Nairobi time."
    )

    available_hourly_dates = sorted(filtered_hourly["weather_date"].unique())

    if not available_hourly_dates:
        st.info("No hourly observations are available for these filters.")
    else:
        selected_hourly_date = st.selectbox(
            "Select an observation day",
            options=available_hourly_dates,
            index=len(available_hourly_dates) - 1,
            format_func=lambda value: value.strftime("%d %B %Y"),
            key="hourly_analysis_selected_date",
        )

        hourly_day = filtered_hourly[
            filtered_hourly["weather_date"] == selected_hourly_date
        ].copy()

        st.caption(
            f"**Selected day:** {selected_hourly_date:%d %B %Y}  |  "
            f"**Hourly observations:** {len(hourly_day):,}  |  "
            f"**Locations represented:** {hourly_day['location_name'].nunique()}"
        )

        left_col, right_col = st.columns(2)

        with left_col:
            st.markdown("**Temperature**")
            fig = render_hourly_line(
                hourly_day,
                "temperature_2m",
                "Temperature (°C)",
                "Hourly temperature",
            )
            st.plotly_chart(
                fig, use_container_width=True, key="hourly_temperature"
            )

            st.markdown("**Precipitation**")
            fig = render_hourly_line(
                hourly_day,
                "precipitation",
                "Precipitation (mm)",
                "Hourly precipitation",
            )
            st.plotly_chart(
                fig, use_container_width=True, key="hourly_precipitation"
            )

            st.markdown("**Cloud Cover**")
            fig = render_hourly_line(
                hourly_day,
                "cloud_cover",
                "Cloud cover (%)",
                "Hourly cloud cover",
            )
            st.plotly_chart(
                fig, use_container_width=True, key="hourly_cloud_cover"
            )

        with right_col:
            st.markdown("**Relative Humidity**")
            fig = render_hourly_line(
                hourly_day,
                "relative_humidity_2m",
                "Relative humidity (%)",
                "Hourly relative humidity",
            )
            st.plotly_chart(
                fig, use_container_width=True, key="hourly_relative_humidity"
            )

            st.markdown("**Wind Speed**")
            fig = render_hourly_line(
                hourly_day,
                "wind_speed_10m",
                "Wind speed (km/h)",
                "Hourly wind speed",
            )
            st.plotly_chart(
                fig, use_container_width=True, key="hourly_wind_speed"
            )

            st.markdown("**Wind Direction and Speed**")
            wind_direction_fig = px.scatter_polar(
                hourly_day,
                r="wind_speed_10m",
                theta="wind_direction_10m",
                color="location_name",
                labels={
                    "wind_direction_10m": "Wind direction (°)",
                    "wind_speed_10m": "Wind speed (km/h)",
                    "location_name": "Location",
                },
                title="Hourly wind direction and speed",
            )
            wind_direction_fig.update_layout(
                template=CHART_TEMPLATE,
                height=390,
                margin=dict(l=24, r=24, t=72, b=85),
                legend=dict(
                    title_text="Location",
                    orientation="h",
                    yanchor="top",
                    y=-0.20,
                    xanchor="left",
                    x=0,
                ),
                polar=dict(
                    angularaxis=dict(direction="clockwise", rotation=90),
                    radialaxis=dict(title="Wind speed (km/h)"),
                ),
            )
            st.plotly_chart(
                wind_direction_fig,
                use_container_width=True,
                key="hourly_wind_direction_polar",
            )

        st.subheader("Hourly Observations")
        display_hourly = (
            hourly_day.sort_values(["location_name", "weather_timestamp"])
            .rename(
                columns={
                    "weather_timestamp": "Time (Africa/Nairobi)",
                    "location_name": "Location",
                    "temperature_2m": "Temperature (°C)",
                    "relative_humidity_2m": "Relative humidity (%)",
                    "precipitation": "Precipitation (mm)",
                    "wind_speed_10m": "Wind speed (km/h)",
                    "wind_direction_10m": "Wind direction (°)",
                    "cloud_cover": "Cloud cover (%)",
                }
            )
        )
        st.dataframe(
            display_hourly,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Temperature (°C)": st.column_config.NumberColumn(format="%.1f"),
                "Relative humidity (%)": st.column_config.NumberColumn(format="%.1f"),
                "Precipitation (mm)": st.column_config.NumberColumn(format="%.2f"),
                "Wind speed (km/h)": st.column_config.NumberColumn(format="%.1f"),
                "Wind direction (°)": st.column_config.NumberColumn(format="%.0f"),
                "Cloud cover (%)": st.column_config.NumberColumn(format="%.0f"),
            },
        )


# ---------------------------------------------------------------------------
# Data provenance
# ---------------------------------------------------------------------------

st.divider()
st.caption(
    "Data source: Open-Meteo Historical Weather API. "
    "These are model-based historical weather estimates, "
    "not necessarily measurements from physical weather stations. "
    "All displayed timestamps use Africa/Nairobi time."
)
