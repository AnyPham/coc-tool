import os

# numpy tự giữ sẵn chừng 30 MB cho mỗi nhân của máy, cả thảy hơn 350 MB, mà tool không dùng tới.
# Phải đặt trước khi nạp numpy.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
