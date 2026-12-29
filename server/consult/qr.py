"""Mã QR cho địa chỉ vào phiên (29-12-2026), vẽ bằng OpenCV có sẵn, không cần thư viện hay Internet."""
import cv2


def rows(text):
    """Các hàng ô vuông của mã QR, "1" là ô đen; đã bỏ viền trắng (trang tự vẽ viền)."""
    options = cv2.QRCodeEncoder_Params()
    options.correction_level = cv2.QRCODE_ENCODER_CORRECT_LEVEL_M
    dark = cv2.QRCodeEncoder_create(options).encode(text) < 128
    ys, xs = dark.any(axis=1).nonzero()[0], dark.any(axis=0).nonzero()[0]
    dark = dark[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]
    return ["".join("1" if cell else "0" for cell in row) for row in dark]
