"""PNG charts embedded in the generated reports.

Matplotlib is imported when the first chart is drawn: it takes memory that instances
without scheduled reports never need.
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta
from io import BytesIO
from typing import NamedTuple

import pytz

from core.report.chart_time_axis import resolve_report_time_axis

_DPI = 100
_SIZE_PX = (800, 500)
_MAX_BAR_LABELS = 12
_BAR_COLOR = '#00A0FF'
_GRID_COLOR = '#ececec'
_TEXT_COLOR = '#2a3f5f'
_EPOCH_UNITS = ((1e17, 1e9), (1e14, 1e6), (1e11, 1e3))
_BUCKET_FORMATS = {'hour': '%H:%M', 'day': '%Y-%m-%d', 'month': '%Y-%m', 'year': '%Y'}


class _Line(NamedTuple):
    metric: str
    label: str
    color: str
    style: str = '-'
    right_axis: bool = False
    filled: bool = False
    scale: float = 1.0


class _LineChart(NamedTuple):
    lines: tuple
    left_title: str
    right_title: str = ''
    title: str = ''
    colored_axes: bool = False


_LINE_CHARTS = {
    'battery': _LineChart(
        lines=(
            _Line('battery_charge', 'Battery Charge (%)', '#4e73df'),
            _Line('battery_runtime', 'Runtime (min)', '#1cc88a', '--', right_axis=True, scale=1 / 60),
            _Line('battery_voltage', 'Battery Voltage (V)', '#f6c23e', ':'),
        ),
        left_title='Charge (%)',
        right_title='Runtime (min)',
        colored_axes=True,
    ),
    'power': _LineChart(
        lines=(
            _Line('ups_realpower', 'Power (W)', '#4e73df', filled=True),
            _Line('ups_load', 'Load (%)', '#e74a3b', '--', right_axis=True),
            _Line('input_voltage', 'Input Voltage (V)', '#f6c23e', ':', right_axis=True),
        ),
        left_title='Power (W)',
        right_title='Load (%) / Voltage (V)',
        title='Power Consumption and Load',
    ),
    'voltage': _LineChart(
        lines=(
            _Line('input_voltage', 'Input Voltage (V)', '#4e73df'),
            _Line('output_voltage', 'Output Voltage (V)', '#1cc88a', '--'),
            _Line('battery_voltage', 'Battery Voltage (V)', '#f6c23e', ':'),
        ),
        left_title='Voltage (V)',
        title='Voltage Readings',
    ),
}


def to_local_time(raw, tz) -> datetime | None:
    """Return the wall-clock time in ``tz`` of a datetime, epoch number or ISO text."""
    if isinstance(raw, str):
        text = raw.strip()
        if text.isdigit():
            raw = int(text)
        else:
            try:
                raw = datetime.fromisoformat(text.replace('Z', '+00:00'))
            except ValueError:
                return None
            if raw.tzinfo is None:
                return raw
    if isinstance(raw, (int, float)):
        seconds = float(raw)
        for threshold, divisor in _EPOCH_UNITS:
            if seconds > threshold:
                seconds /= divisor
                break
        try:
            raw = datetime.fromtimestamp(seconds, tz=pytz.UTC)
        except (OSError, OverflowError, ValueError):
            return None
    if not isinstance(raw, datetime):
        return None
    if raw.tzinfo is None:
        raw = pytz.UTC.localize(raw)
    return raw.astimezone(tz).replace(tzinfo=None)


def build_series(points, tz, scale: float = 1.0) -> list[tuple[datetime, float]]:
    """Return sorted (local time, value) pairs, without the points that cannot be read."""
    series = []
    for point in points or []:
        if not isinstance(point, dict):
            continue
        moment = to_local_time(point.get('timestamp', point.get('x')), tz)
        try:
            value = float(point.get('value', point.get('y')))
        except (TypeError, ValueError):
            continue
        if moment is not None:
            series.append((moment, value * scale))
    return sorted(series, key=lambda item: item[0])


def _bucket_start(moment: datetime, size: str) -> datetime:
    if size == 'hour':
        return moment.replace(minute=0, second=0, microsecond=0)
    midnight = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    if size == 'day':
        return midnight
    return midnight.replace(day=1) if size == 'month' else midnight.replace(month=1, day=1)


def _next_bucket(start: datetime, size: str) -> datetime:
    if size == 'hour':
        return start + timedelta(hours=1)
    if size == 'day':
        return start + timedelta(days=1)
    if size == 'month':
        return (start + timedelta(days=32)).replace(day=1)
    return start.replace(year=start.year + 1)


def _bucket_size(start: datetime, end: datetime) -> str:
    if start.date() == end.date() or end - start <= timedelta(days=1):
        return 'hour'
    if end - start <= timedelta(days=31):
        return 'day'
    months = (end.year - start.year) * 12 + end.month - start.month + 1
    return 'month' if months <= 24 else 'year'


def bucket_costs(series, start: datetime, end: datetime) -> tuple[str, list[datetime], list[float]]:
    """Sum the costs by hour, day, month or year, with a zero for the empty buckets."""
    if end < start:
        start, end = end, start
    size = _bucket_size(start, end)
    totals: dict[datetime, float] = {}
    for moment, cost in series:
        bucket = _bucket_start(moment, size)
        totals[bucket] = totals.get(bucket, 0.0) + max(0.0, cost)
    if start.date() == end.date():
        start, end = _bucket_start(start, 'day'), start.replace(hour=23)
    buckets = []
    cursor = _bucket_start(start, size)
    while cursor <= end:
        buckets.append(cursor)
        cursor = _next_bucket(cursor, size)
    return size, buckets, [totals.get(bucket, 0.0) for bucket in buckets]


def _new_figure():
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(_SIZE_PX[0] / _DPI, _SIZE_PX[1] / _DPI), dpi=_DPI, layout='constrained')
    FigureCanvasAgg(figure)
    return figure


def _empty_figure(chart_type: str):
    figure = _new_figure()
    figure.text(0.5, 0.5, f'No {chart_type} data available for the selected period',
                ha='center', va='center', fontsize=12, color=_TEXT_COLOR)
    return figure


def _style_axis(axis):
    axis.tick_params(colors=_TEXT_COLOR, labelsize=9, length=0)
    for spine in axis.spines.values():
        spine.set_visible(False)


def _energy_figure(data: dict, tz):
    series = build_series(data.get('data'), tz)
    if not series:
        return _empty_figure('energy')
    start = to_local_time(data.get('from_date'), tz) or series[0][0]
    end = to_local_time(data.get('to_date'), tz) or series[-1][0]
    size, buckets, costs = bucket_costs(series, start, end)
    labels = [bucket.strftime(_BUCKET_FORMATS[size]) for bucket in buckets]
    step = -(-len(buckets) // _MAX_BAR_LABELS)

    figure = _new_figure()
    axis = figure.add_subplot()
    axis.bar(range(len(buckets)), costs, width=0.85, color=_BAR_COLOR)
    axis.set_xticks(range(0, len(buckets), step), labels[::step], rotation=0 if size == 'hour' else 45)
    axis.set_xlabel('Hour' if size == 'hour' else 'Date', color=_TEXT_COLOR)
    axis.set_ylabel('Energy Cost', color=_BAR_COLOR)
    axis.set_ylim(bottom=0, top=None if any(costs) else 1)
    _style_axis(axis)
    axis.tick_params(axis='y', colors=_BAR_COLOR)
    return figure


def _line_figure(chart_type: str, data: dict, tz):
    from matplotlib.dates import AutoDateLocator, DateFormatter

    chart = _LINE_CHARTS[chart_type]
    timeseries = data.get('timeseries') or {}
    drawn = [(line, build_series(timeseries.get(line.metric), tz, line.scale)) for line in chart.lines]
    drawn = [(line, series) for line, series in drawn if series]
    if not drawn:
        return _empty_figure(chart_type)

    figure = _new_figure()
    left = figure.add_subplot()
    _style_axis(left)
    left.grid(color=_GRID_COLOR)
    left.set_axisbelow(True)
    left.set_ylabel(chart.left_title, color=_TEXT_COLOR)
    right = None
    if any(line.right_axis for line, _ in drawn):
        right = left.twinx()
        _style_axis(right)
        right.set_ylabel(chart.right_title, color=_TEXT_COLOR)

    handles = []
    for line, series in drawn:
        axis = right if line.right_axis else left
        moments, values = zip(*series)
        marker = 'o' if len(series) == 1 else None
        handles += axis.plot(moments, values, color=line.color, linestyle=line.style,
                             linewidth=2, marker=marker, label=line.label)
        if line.filled:
            axis.fill_between(moments, values, color=line.color, alpha=0.1, linewidth=0)
            axis.set_ylim(bottom=min(0, *values))
    if chart.colored_axes:
        for line, _ in reversed(drawn):
            axis = right if line.right_axis else left
            axis.yaxis.label.set_color(line.color)
            axis.tick_params(axis='y', colors=line.color)

    local_series = {line.metric: [{'x': moment} for moment, _ in series] for line, series in drawn}
    axis_title, tick_format = resolve_report_time_axis(local_series)
    left.xaxis.set_major_locator(AutoDateLocator(maxticks=9))
    left.xaxis.set_major_formatter(DateFormatter(tick_format))
    moments = [moment for _, series in drawn for moment, _ in series]
    if min(moments) == max(moments):
        left.set_xlim(moments[0] - timedelta(minutes=30), moments[0] + timedelta(minutes=30))
    if axis_title != 'Time':
        left.tick_params(axis='x', labelrotation=30)
    left.set_xlabel(axis_title, color=_TEXT_COLOR)
    left.legend(handles=handles, loc='lower center', bbox_to_anchor=(0.5, 1), ncols=len(handles),
                frameon=False, fontsize=9, labelcolor=_TEXT_COLOR)
    if chart.title:
        figure.suptitle(chart.title, fontsize=14, color=_TEXT_COLOR)
    return figure


def render_report_chart(chart_type: str, data: dict, tz) -> str:
    """Draw a report chart and return it as a PNG data URL."""
    figure = _energy_figure(data, tz) if chart_type == 'energy' else _line_figure(chart_type, data, tz)
    image = BytesIO()
    figure.savefig(image, format='png', facecolor='white')
    return f"data:image/png;base64,{base64.b64encode(image.getvalue()).decode('ascii')}"
