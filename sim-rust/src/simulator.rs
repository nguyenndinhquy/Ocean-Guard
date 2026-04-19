// =============================================================================
// simulator.rs — Vòng lặp giả lập từng tàu
//
// Nhiệm vụ:
//   Chứa async task `simulate_vessel` — chạy trong Tokio task riêng cho mỗi tàu.
//
//   Luồng xử lý:
//     1. Khởi tạo VesselState cho tàu
//     2. Kết nối TCP tới processor-py (với exponential back-off nếu thất bại)
//     3. Vòng lặp gửi: update_position → gửi position report → gửi static (nếu đến lịch)
//     4. Nếu ghi lỗi → reconnect (quay lại bước 2)
//
//   Cũng chứa helper `write_line` — ghi 1 JSON Line lên TcpStream.
//
// Code hiện tại: main.rs lines 462–551 (chuyển sang đây)
// =============================================================================

// TODO: Chuyển hàm write_line() từ main.rs sang đây

// TODO: Chuyển hàm simulate_vessel() từ main.rs sang đây
//       Signature:
//         pub async fn simulate_vessel(mmsi: u32, vessel_index: u32, server_addr: String)
