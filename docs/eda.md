# Khám phá dữ liệu (EDA)

Dữ liệu NYC TLC High Volume FHV, 3 tháng 2025-01 đến 2025-03.

| Tháng | Số cuốc | Thiếu thời gian | Thiếu zone | Zone không xác định (264, 265) |
|-------|--------:|----------------:|-----------:|-------------------------------:|
| 2025-01 | 20.405.666 | 0 | 0 | 773 |
| 2025-02 | 19.339.461 | 0 | 0 | 709 |
| 2025-03 | 20.536.879 | 0 | 0 | 805 |

## Bảng đã gộp (zone × giờ)

- 4,6% số ô bằng 0, nên dùng WAPE thay vì MAPE.
- Số cuốc mỗi ô: trung vị 71, phân vị 99 là 553, lớn nhất 1.535.
- 2 trong 263 zone không có cuốc nào. 50 zone đông nhất chiếm 45,2% số cuốc.

## Mẫu lặp lại

- Theo giờ (trung bình toàn thành phố): thấp nhất lúc 3 giờ (khoảng 9.300 cuốc), đỉnh sáng 8 giờ
  (35.700), đỉnh tối 18 giờ (40.100).
- Theo thứ (trung bình cả ngày): thấp nhất thứ Hai (582 nghìn), cao nhất thứ Bảy (769 nghìn).

Vì mẫu theo tuần rất rõ, baseline "cùng giờ tuần trước" đã khá mạnh.

## Đổi giờ mùa hè (DST)

Ngày 2025-03-09 đồng hồ nhảy từ 2 giờ sang 3 giờ. Khung 2 giờ chỉ có 85 cuốc, trong khi giờ trước
có 34.385 và giờ sau có 26.687. Dự án giữ nguyên, không sửa: chỉ ảnh hưởng một giờ trong năm
(và lặp lại ở lag của ngày hôm sau, tuần sau).
