# 工具链

P00 已本地加载 Python 3.13.5、Pillow 12.1.0、OpenCV 5.1.0、NumPy 2.4.1。既有 PSD 与 AE AEP 保存在制作工程，Photoshop 的历史 PSD/蒙版工作及本机 Wallpaper Engine 4K 场景有文件证据。P00 未启动 Photoshop 或 AE，也未复测引擎播放。引擎场景和资产链的版本以路径与哈希验证。既有文档记录 Wallpaper Engine 2.8.42 的原生编译工具。

| WaveSpeed ID | 已有实际证据 | 输入、限制与注意点 |
|---|---|---|
| wavespeed-ai/sam3-image-rle | T04/T05 等。T05 成功计费项每次 $0.005，也有退款 | 输入图、局部正负点、提示与框，回传 RLE。前景点 1，背景点 0。不能生成连续 Alpha |
| wavespeed-ai/flux-fill-dev | T04.1 局部细茎、T06 小缺口。T06 记录每笔 $0.035 | image、mask_image 白区编辑黑区保护，逐次核实。既有流程限制局部最长边 1536 |
| google/nano-banana-2.1/edit | T03、T04、T06.2 等。T06.2 三次 2K 扣款 $0.0648、$0.0648、$0.0630 | 多图参考，历史接口无精确独立蒙版，PNG， T06.2 使用 2K 1:1，关闭图像及网页搜索。对齐后由本地蒙版回贴 |
| bria/fibo-2.0/edit | T00–T01 对照试验 | 单图 images 加 mask_image，白编辑黑保护，PNG。历史效果需逐区验证 |
| openai/gpt-image-2/edit | T03 局部采用，T04 未采用且该笔 $0.4465 | 历史接口多参考图，无独立精确蒙版。尺寸、质量和费用逐次核实 |

这些金额是历史实扣。调用前从当前接口查询参数、分辨率、价格和蒙版定义。既有调用和 schema 位置为本地 `02_Workspace/<任务>/Model`，保留原始记录在本地。

T06.4 重新核对 WaveSpeed schema。FLUX 的 `size` 为 `宽*高`，官方页面给出的轴范围为 256–1536，白编辑、黑保护。1536×1024 上下文以 2× 处理小范围额头残影。上部有可采用结果，含新灰蓝斑点的下部被淘汰。SAM3 在 520×365 的 E1 图中取得有用的发束轮廓，但误收耳饰少量边缘。F5 返回漏下束末梢且夹选皮肤，需按 C 重新限定。三次实扣分别为 $0.005、$0.005、$0.035。

本地入口包括 `07_Tools/rebuild_preview.py`、`07_Tools/t063_head.py`、`07_Tools/t063_review.py`、`07_Tools/t063_publish.py`、`Tools/compile_foam.py`、`Tools/verify_compiled_foam.py`、`Tools/compile_static_texture.py`、`Tools/render_shore_preview.py`。

T06.5 使用四次单目标 SAM3、四次 FLUX 和一次 Nano Banana 2.1，实扣 0.2194 美元。上、下贴脸束分别分割，SAM 轮廓只帮助确定归属。按真实定根变形的反投影限制 D3 隐边，第二次 FLUX 使用初版反相露底定位，筛选出连续暗色。Nano 2K 1:1 多参考用于 D1，尽管保持裁切，耗费 0.0594 美元且重画过多，未采用。记录含输入和逐笔账单。审查原尺寸图片后再筛选回贴。
