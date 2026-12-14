"""Điểm chạy từ dòng lệnh cho từng bước của pipeline.

Chạy tay và Airflow đều gọi cùng các lệnh này, ví dụ:
    python -m ride_demand.pipeline prepare --months 2025-01 2025-02 2025-03
    python -m ride_demand.pipeline predict --run-date 2025-03-20
    python -m ride_demand.pipeline set-champion --version 2   # rollback model

Mỗi lệnh được ghi vào bảng pipeline_runs, nên cần PostgreSQL đang chạy.
"""

import argparse
import logging
from datetime import date, timedelta

from ride_demand import db
from ride_demand.batch.load import load_actuals, load_zones
from ride_demand.batch.monitor_features import run_feature_monitoring
from ride_demand.batch.predict import run_batch_prediction
from ride_demand.config import Settings
from ride_demand.data import download, validate
from ride_demand.dates import month_of
from ride_demand.features import aggregate, build
from ride_demand.training import registry
from ride_demand.training.train import run_training

logger = logging.getLogger(__name__)


# Mỗi hàm bước trả về số dòng đã xử lý để ghi vào pipeline_runs


def target_month(args: argparse.Namespace) -> str:
    """Tháng cần xử lý: chỉ định thẳng, hoặc suy ra từ run_date (dữ liệu của hôm trước)."""
    return args.month or month_of(args.run_date - timedelta(days=1))


def ingest(settings: Settings, args: argparse.Namespace) -> int:
    download.download_zone_lookup(settings.data_dir)
    download.download_trips(target_month(args), settings.data_dir)
    return 0


def validate_raw(settings: Settings, args: argparse.Namespace) -> int:
    month = target_month(args)
    path = download.raw_trips_path(settings.data_dir, month)
    validate.validate_raw(path, month, min_rows=settings.min_raw_rows)
    return 0


def aggregate_demand(settings: Settings, args: argparse.Namespace) -> int:
    month = target_month(args)
    raw_path = download.raw_trips_path(settings.data_dir, month)
    demand = aggregate.aggregate_month(raw_path, month)
    # Kiểm tra trước rồi mới ghi: dữ liệu lỗi không được lọt xuống bước sau
    validate.validate_hourly(demand, month)
    aggregate.save_hourly_demand(demand, settings.data_dir, month)
    return len(demand)


def make_features(settings: Settings, args: argparse.Namespace) -> int:
    features = build.build_features(build.load_demand(settings.data_dir))
    build.save_features(features, settings.data_dir)
    return len(features)


def prepare(settings: Settings, args: argparse.Namespace) -> int:
    """Chạy trọn phần dữ liệu cho các tháng đã chọn."""
    for month in args.months:
        month_args = argparse.Namespace(month=month, run_date=None)
        ingest(settings, month_args)
        validate_raw(settings, month_args)
        aggregate_demand(settings, month_args)
    return make_features(settings, args)


def train(settings: Settings, args: argparse.Namespace) -> int:
    # Không chỉ định ngày (ví dụ train lại do cảnh báo) thì dừng ở "hôm nay" giả lập,
    # để model không học dữ liệu mà hệ thống coi là chưa xảy ra
    run_training(settings, args.run_date or db.simulated_today(settings))
    return 0


def actuals(settings: Settings, args: argparse.Namespace) -> int:
    # Chạy sáng ngày run_date thì số thực tế mới nhất là của hôm trước
    return load_actuals(settings, args.run_date - timedelta(days=1))


def predict(settings: Settings, args: argparse.Namespace) -> int:
    load_zones(settings)
    return run_batch_prediction(settings, args.run_date)


def monitor_features(settings: Settings, args: argparse.Namespace) -> int:
    return run_feature_monitoring(settings, args.run_date)


def set_champion(settings: Settings, args: argparse.Namespace) -> int:
    """Rollback model: trỏ alias champion về version khác."""
    registry.set_champion(settings, args.version)
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Các bước của pipeline dự báo nhu cầu")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, step) -> argparse.ArgumentParser:
        command = commands.add_parser(name)
        command.set_defaults(step=step)
        return command

    add("init-db", None)
    for name, step in (
        ("ingest", ingest),
        ("validate-raw", validate_raw),
        ("aggregate", aggregate_demand),
    ):
        group = add(name, step).add_mutually_exclusive_group(required=True)
        group.add_argument("--month", help="YYYY-MM")
        group.add_argument("--run-date", type=date.fromisoformat)
    add("features", make_features)
    add("prepare", prepare).add_argument("--months", nargs="+", required=True)
    add("train", train).add_argument("--run-date", type=date.fromisoformat)
    for name, step in (
        ("load-actuals", actuals),
        ("predict", predict),
        ("monitor-features", monitor_features),
    ):
        add(name, step).add_argument("--run-date", type=date.fromisoformat, required=True)
    add("set-champion", set_champion).add_argument("--version", required=True)

    return parser.parse_args(argv)


def describe_target(args: argparse.Namespace) -> str | None:
    """Job này làm cho tháng nào / ngày nào, để đọc lại trong pipeline_runs."""
    for name in ("month", "run_date", "months", "version"):
        value = getattr(args, name, None)
        if value:
            return " ".join(value) if isinstance(value, list) else str(value)
    return None


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    # httpx ghi log mỗi request ở mức INFO, không cần thiết
    logging.getLogger("httpx").setLevel(logging.WARNING)
    args = parse_args(argv)
    settings = Settings()

    db.init_schema(settings)
    if args.command == "init-db":
        return
    with db.track_run(settings, args.command, describe_target(args)) as run:
        run.row_count = args.step(settings, args)


if __name__ == "__main__":
    main()
