# Các quyết định thiết kế

Mỗi mục: chọn gì, vì sao, đánh đổi gì. Đây là phần nên đọc kỹ trước khi trình bày.

## Dữ liệu và model

**Ngày giả lập.** TLC công bố trễ khoảng 2 tháng nên không có "hôm nay". Mọi job nhận
`run_date` và chỉ được đọc dữ liệu trước ngày đó. Đánh đổi: không phải hệ thống thời gian thực.

**Nhu cầu = số cuốc theo giờ đón.** Đơn giản, nhưng không đếm được yêu cầu không có xe nhận.

**Feature chỉ nhìn dữ liệu cũ hơn 24 giờ.** Dự báo một lần cho cả ngày, nên lúc dự báo chưa
biết gì về ngày đó. Có test chống leakage trong `tests/test_features.py`.

**Train và dự báo dùng chung một câu SQL** (`features.sql`), để không bị lệch feature.

**LightGBM với loss L1, không tuning.** Khớp metric WAPE và đủ thắng baseline.

**Chia train/valid/test theo thời gian.** Test là 14 ngày cuối.

**Model được đăng ký chính là model đã chấm điểm**, không train lại trên toàn bộ dữ liệu.
Đơn giản và trung thực, đổi lại model không học 28 ngày mới nhất.

## Serving

**Batch trước, online sau.** Nhu cầu theo giờ của ngày mai tính trước được, API chỉ đọc
PostgreSQL nên nhanh và vẫn chạy khi MLflow tắt.

**API tách thư viện riêng.** Image API không có pandas, LightGBM, MLflow.

**`/health` không đụng database, `/ready` có.** Mất database không có nghĩa là phải khởi động
lại API.

**`/metrics` bị chặn khi đi qua tunnel công khai.**

## Monitoring feature

**PSI tự viết** (`monitoring/drift.py`), không dùng Evidently: khoảng 20 dòng, giải thích được từng
dòng, không thêm thư viện nặng. Đánh đổi: chỉ có một thước đo, không có báo cáo dựng sẵn.

**Mốc so sánh là đúng dữ liệu champion đã train**, đọc `train_start`/`train_end` từ MLflow. Chạy bù
ngày cũ thì cũng so với champion hiện tại, không phải model đã dự báo ngày đó.

**Chỉ đo lag, rolling và giá trị dự báo.** Một ngày chỉ có một thứ và một tháng nên các feature
lịch lúc nào cũng "lệch".

**Ngưỡng 0,25** là quy ước thường dùng. Trên dữ liệu tháng 3/2025, PSI bình thường cao nhất là
0,11; khi cố tình đổi 60% số dòng một ngày thành 0 thì `lag_24h` lên 1,46.

**Drift chỉ cảnh báo, không tự train lại.** Đầu vào lệch chưa chắc model sai, và nếu do dữ liệu
hỏng thì train lại sẽ học luôn cái hỏng. Chỉ sai số thật (`model-degraded`) mới trigger train.

**PSI đo trên cả thành phố**, nên một khu vực nhỏ bị hỏng dữ liệu có thể không đủ làm PSI tăng.

## Pipeline và deploy

**Mọi lệnh ghi là upsert**, nên chạy lại cùng một ngày không tạo dòng trùng.

**Airflow chỉ gọi dòng lệnh.** Thư viện pipeline nằm ở môi trường Python riêng trong image,
tránh xung đột phiên bản với Airflow.

**Webhook giữa Grafana và Airflow.** API Airflow 3 cần token ngắn hạn.

**Một file Compose, hai môi trường.** Prod là project `ride-demand-prod` với `.env.prod`.

**Image gắn tag bằng git SHA.** Rollback code là deploy lại SHA cũ. Rollback model là đổi alias
`champion`. Hai việc độc lập.

**Deploy kiểu kéo về (pull).** Chạy `scripts/deploy.sh` trên máy đích, không cài self-hosted
runner vì repo đang public.

## Hạn chế đã biết

- Chạy trên một máy, không có dự phòng.
- Cổng chất lượng chỉ yêu cầu model mới tốt hơn, dù chênh rất nhỏ (lần diễn tập: 0,1224 so với
  0,1230). Thực tế nên đặt mức cải thiện tối thiểu.
- Image MLflow chỉ ghim phiên bản MLflow và driver, không khóa thư viện phụ thuộc.
- Grafana đọc PostgreSQL bằng tài khoản có quyền ghi. Nên tạo tài khoản chỉ đọc.
- API chưa có xác thực và giới hạn tốc độ; chỉ mở công khai trong lúc demo.
- Cấu hình Prometheus và Grafana lấy từ thư mục repo trên máy, không đóng trong image, nên
  rollback chúng phải checkout lại code.
- Cảnh báo thường chỉ xem trên Grafana và trong log của webhook, chưa gửi email hay Slack.
- Đổi giờ mùa đông làm một giờ bị đếm gấp đôi.
- Đổi giờ mùa hè làm một giờ không tồn tại: 02:00 ngày 09/03/2025 chỉ có 85 cuốc, model vẫn dự báo
  bình thường. Riêng giờ này đẩy WAPE của khung 2 giờ sáng trong tháng 3 từ 21% lên 38%. Hướng sửa:
  xử lý thời gian theo múi giờ New York, hoặc loại giờ đó khi train và chấm điểm.
