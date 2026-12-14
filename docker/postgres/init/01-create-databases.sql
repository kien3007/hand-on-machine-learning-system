-- Chỉ chạy khi volume PostgreSQL còn trống (lần khởi động đầu tiên).
-- Database ứng dụng do biến POSTGRES_DB tạo sẵn; đây là hai database của công cụ.
CREATE DATABASE mlflow;
CREATE DATABASE airflow;
