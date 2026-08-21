/**
 * Danh sách chuẩn cho app "Che dòng PDF".
 *
 * Dùng 2 lần, theo thứ tự:
 *   1. Chạy hàm taoMau()  -> tự tạo 3 tab và điền sẵn danh sách khởi đầu.
 *   2. Triển khai -> Ứng dụng web -> dán URL vào app. Xong.
 *
 * Sau này thêm hãng mới thì gõ thẳng vào Sheet, KHÔNG cần đụng tới script,
 * cũng không cần triển khai lại. App tải mới mỗi lần bấm "Tải danh sách".
 */

// ------------------------------------------------- chạy MỘT LẦN để tạo mẫu
/**
 * Tạo 3 tab và điền danh sách khởi đầu.
 *
 * Danh sách này lấy từ chính 3 file mẫu (TP, MWG, Payoo) nên bám sát dữ liệu
 * thật, NHƯNG vẫn phải đọc soát lại: nó do máy đọc ra, một số tên có thể sai
 * chính tả hoặc thiếu. Xem mục "Cần soát lại" trong tài liệu hướng dẫn.
 *
 * Chạy lại hàm này sẽ KHÔNG ghi đè tab đã có dữ liệu.
 */
function taoMau() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  if (!ss) {
    throw new Error('Script nay chua gan voi Sheet nao. Hay mo Google Sheet, vao ' +
                    'Tien ich mo rong > Apps Script roi dan lai ma vao do.');
  }
  dienTab(ss, 'Hang',  'Tên hãng',      HANG);
  dienTab(ss, 'Nhom',  'Tên nhóm hàng', NHOM);
  dienTab(ss, 'BoQua', 'Nhãn bỏ qua',   BO_QUA);

  var tin = 'Xong. Da tao 3 tab: Hang (' + HANG.length + '), Nhom (' + NHOM.length +
            '), BoQua (' + BO_QUA.length + '). Hay doc soat lai danh sach roi moi Trien khai.';
  Logger.log(tin);
  // toast thay cho alert: khong doi nguoi dung bam OK, va khong can quyen giao dien.
  try { ss.toast(tin, 'CK Hub', 12); } catch (e) {}
}

function dienTab(ss, ten, tieuDe, ds) {
  var sh = ss.getSheetByName(ten) || ss.insertSheet(ten);
  if (sh.getLastRow() > 1) return;          // đã có dữ liệu -> không đụng vào
  sh.getRange(1, 1).setValue(tieuDe).setFontWeight('bold');
  sh.getRange(2, 1, ds.length, 1).setValues(ds.map(function (x) { return [x]; }));
  sh.setFrozenRows(1);
  sh.autoResizeColumn(1);
}

// ---------------------------------------------------------------- phần chạy
/** App gọi vào đây để lấy danh sách. */
function doGet() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  return ContentService
    .createTextOutput(JSON.stringify({
      hang:   docCot(ss, 'Hang'),
      nhom:   docCot(ss, 'Nhom'),
      bo_qua: docCot(ss, 'BoQua')
    }))
    .setMimeType(ContentService.MimeType.JSON);
}

/** Đọc cột A của một tab, bỏ dòng tiêu đề và các ô trống. */
function docCot(ss, tenTab) {
  var sh = ss.getSheetByName(tenTab);
  if (!sh) return [];
  var last = sh.getLastRow();
  if (last < 2) return [];
  return sh.getRange(2, 1, last - 1, 1).getValues()
    .map(function (r) { return String(r[0]).trim(); })
    .filter(function (v) { return v.length > 0; });
}

// ------------------------------------------------------- danh sách khởi đầu
var HANG = [
  'Acer', 'Alaska', 'Alpha Works',
  'Amazfit', 'AOSMITH', 'Apple',
  'Aqua', 'Ariston', 'Asus',
  'Atlantic', 'AUX', 'Ava',
  'Beats', 'Bluestone', 'Bobos',
  'Bosch', 'BOSS', 'Casio',
  'Casper', 'Citizen', 'Comfee',
  'Daikin', 'DAIKIOSAN', 'Dalton',
  'Dell', 'DJI', 'Dreame',
  'Ecoflow', 'Ecovacs', 'Electrolux',
  'ELIO', 'Enkor', 'Ferroli',
  'FUNIKI', 'Garmin', 'GIGABYTE',
  'GONEO', 'Gree', 'Hafele',
  'Haier', 'Harman Kardon', 'Hawonkoo',
  'Hector', 'Hisense', 'Hitachi',
  'HK THUNDER', 'Honor', 'HP',
  'Huawei', 'Hyundai', 'Hòa Phát',
  'imoo', 'Insta360', 'Jammy',
  'JBL', 'Joyoung', 'Junger',
  'KAFF', 'Kangaroo', 'KAROFI',
  'Kidcare', 'KoriHome', 'Lenovo',
  'LG', 'LIVOTEC', 'Malloca',
  'Marshall', 'Masstel', 'Merec',
  'Midea', 'Mobell', 'MODI',
  'Motorola', 'MSI', 'MUTOSI',
  'MVW', 'Mykid', 'NAGAKAWA',
  'Nanomax', 'Oppo', 'ORIENT',
  'Panasonic', 'Philips', 'Pramie',
  'Rapido', 'Realme', 'Roborock',
  'Robot', 'Rossi', 'Samsung',
  'Sanaky', 'Sharp', 'SingPc',
  'SMILE KID', 'Sony', 'SOUNDCORE',
  'Stiebel Eltron', 'Sumico', 'Sunhouse',
  'SunTek', 'Tan A Đại Thành', 'TCL',
  'TECNO', 'Tefal', 'Teka',
  'Thế Giới Di Động', 'THỐNG NHẤT', 'Tiger',
  'Tineco', 'Toshiba', 'Vivo',
  'Xiaomi', 'Zenbos', 'Điện Máy Xanh',
];

var NHOM = [
  'Bàn ủi hơi nước đứng', 'Bếp gas âm',
  'Bếp điện âm', 'Bếp điện đôi',
  'Dàn máy', 'Dịch vụ bảo hành 1 đổi 1 Thợ Điện Máy Xanh',
  'Dịch vụ Bảo hành mở rộng Thợ Điện Máy Xanh', 'Dịch vụ thay Lõi Lọc Thợ Điện Máy Xanh',
  'Dịch vụ vệ sinh máy lạnh Thợ Điện Máy Xanh', 'Hút bụi cây',
  'Hút Bụi Robot', 'Hút mùi/ hút khói',
  'Laptop', 'Loa di động',
  'Loa Karaoke', 'Loa Partybox',
  'Loa vi tính IMEI', 'Lò nướng',
  'Lò nướng âm', 'Lọc nước dạng tủ đứng',
  'Lọc nước âm tủ/trên bàn', 'Màn hình Máy tính để bàn',
  'Máy chơi game', 'Máy giặt IMEI',
  'Máy in Fax', 'Máy lạnh IMEI',
  'Máy lọc không khí', 'Máy lọc nước điện giải',
  'Máy nước nóng', 'Máy nước nóng lạnh',
  'Máy rửa chén', 'Máy sấy lồng ngang',
  'Máy tính bảng', 'Máy tính nguyên bộ',
  'Máy tạo/hút ẩm', 'Máy ép trái cây',
  'Nồi cơm cao tần', 'Nồi cơm điện tử',
  'Phụ Kiện công nghệ', 'Phụ kiện tiện ích Apple',
  'Phụ kiện Âm Thanh Apple', 'Pin sạc dự phòng',
  'Quạt điều hòa', 'Smartband',
  'Smartphone', 'Smartwatch',
  'Tai Nghe Bluetooth', 'Tivi LED IMEI',
  'Tủ lạnh IMEI', 'Tủ mát',
  'Tủ đông', 'Xay Sinh tố',
  'Xay ép/Khác', 'Xe Đạp Người Lớn',
  'Áp suất/Lẩu/chiên/nướng', 'Đèn năng lượng mặt trời',
  'Đồng hồ Nam Dây da', 'Đồng hồ Nam Dây khác',
  'Đồng hồ Nam Dây kim loại', 'Đồng hồ Nữ Dây da',
  'Đồng hồ Nữ Dây khác', 'Đồng hồ Nữ Dây kim loại',
  'Đồng hồ Trẻ em', 'Đồng hồ Unisex Dây kim loại',
  'Đồng hồ định vị trẻ em', 'Ổn Áp',
];

// Nhãn KHÔNG phải hãng/nhóm: dòng kết toán, dòng hoàn tiền. App bỏ qua khi
// đối chiếu nên không báo nhầm là "hãng mới".
var BO_QUA = [
  'Grand Total', 'Tổng cộng',
  'Hoàn tiền', 'Tổng chi phí',
  'Chiết khấu',
];
