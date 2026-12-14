# Runbook: xử lý khi có cảnh báo

Tên mỗi mục trùng với uid của cảnh báo trong Grafana. Xem cảnh báo trên Grafana, hoặc
`docker compose logs webhook`.

Ở prod, thay `docker compose` bằng `bash scripts/prod.sh` (đừng gọi thẳng `docker compose -p ...`,
vì sẽ mất thông tin image đang chạy).

## api-down

1. Xem container: `docker compose ps api`
2. Xem log: `docker compose logs --tail 100 api`
3. Nếu vừa deploy: `bash scripts/rollback.sh`
4. Nếu không: `docker compose up -d api`

## api-latency

1. Dashboard "Service": route nào chậm, lưu lượng có tăng không, RAM có chạm giới hạn 512 MB không.
2. Kiểm tra database: `docker compose logs --tail 100 postgres`
3. Chậm sau deploy thì rollback.

## api-errors

1. Tìm log lỗi: `docker compose logs api | grep -E "ERROR|status=5"`
2. Mỗi dòng có `request_id` để lần theo.
3. Toàn lỗi 503 nghĩa là database: kiểm tra `/ready` và container `postgres`.

## pipeline-failed

1. Dashboard "Pipeline": xem cột `error` của job lỗi. Job ở `running` quá lâu thường là bị kill
   giữa chừng (hết RAM hoặc quá `execution_timeout`).
2. Xem log task trong Airflow (http://localhost:8080).
3. Lỗi `không đạt [...]`: dữ liệu không qua kiểm tra. Đừng nới kiểm tra ngay; xem file nguồn.
4. Sửa xong thì chạy lại. Job chạy lại an toàn vì ghi kiểu upsert.

## forecast-stale

1. Scheduler còn chạy không: `docker compose --profile orchestration ps`
2. DAG `nightly_forecast` có đang bị pause không.
3. Chạy tay: trigger DAG với `run_date`, hoặc `make predict DATE=<ngày>`.

Lưu ý: với ngày giả lập, cảnh báo này sẽ nổ nếu hơn 26 giờ không chạy dự báo. Đó là đúng thiết kế.

## feature-drift

Đầu vào của model đang khác lúc train. Cảnh báo này **không** tự train lại: lệch chưa chắc đã sai,
và nếu nguyên nhân là dữ liệu hỏng thì train lại sẽ học luôn cái hỏng.

1. Dashboard "Data & Feature": feature nào lệch, lệch từ ngày nào, bảng "Chi tiết ngày mới nhất".
2. Tỉ lệ số 0 tăng vọt hoặc số cuốc thực tế tụt: nghi dữ liệu nguồn thiếu. Xem file thô của
   ngày đó và dashboard "Pipeline". Sửa dữ liệu rồi chạy lại pipeline cho ngày đó.
3. Dữ liệu đúng mà nhu cầu thật sự đổi (ngày lễ, thời tiết xấu): xem dashboard "Model".
   Sai số tăng thì train lại; sai số vẫn ổn thì chỉ cần theo dõi.

## model-degraded

Grafana tự gọi webhook để trigger DAG `train_model`. Việc cần làm:

1. Xem log webhook: `docker compose logs webhook`
2. Xem kết quả train trong MLflow (http://localhost:5000): tag `gate_passed`, `gate_reason`.
3. Model mới qua cổng: chạy lại dự báo cho các ngày bị ảnh hưởng.
4. Không qua cổng: champion cũ được giữ. Điều tra dữ liệu (dashboard "Model": bias, zone sai nhiều;
   dashboard "Pipeline": số dòng bất thường). Train lại không chữa được lỗi dữ liệu.

## Rollback model

1. Trong MLflow, tìm số version muốn quay về.
2. `uv run python -m ride_demand.pipeline set-champion --version <số>`
3. **Chạy lại dự báo**: `uv run python -m ride_demand.pipeline predict --run-date <ngày>`.
   Đổi alias không tự sửa các dự báo đã ghi vào database.

## Rollback code

`bash scripts/rollback.sh` (về bản ngay trước) hoặc `bash scripts/rollback.sh <git-sha>`.

Schema database chỉ được thêm, không xóa hay đổi tên cột, để bản code cũ vẫn chạy được.

## Backup và khôi phục

- `bash scripts/backup.sh` ghi vào `backups/<thời-gian>/`.
- `bash scripts/restore.sh backups/<thời-gian>` ghi đè dữ liệu hiện tại.
