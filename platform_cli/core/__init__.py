"""业务内核。

本包只包含平台接口、下载、导出等纯逻辑，禁止依赖 CLI 相关设施
（argparse、input、sys.argv、print 呈现等），以便被多种壳复用。
"""
